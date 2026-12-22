"""Phase 6: Evidence-Grounded AI Educational Assistant.

Strict grounding & honesty principles:
- Strictly enforces the same Teacher / Administrator role scope as the dashboards.
- Answers are computed directly from SQLite records and Phases 3–5 analytics engines.
- Never invents student IDs, attendance, scores, or prediction results.
- Distinguishes Actual Data, Model Predictions, and Suggested Templates / Hypotheticals.
- Supports optional backend-only external LLM API (OPENAI_API_KEY or GEMINI_API_KEY)
  with keys never exposed to frontend code. When no external API key is configured,
  runs a clearly labeled Analytics-Grounded Assistant Fallback.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from typing import Any

import httpx

from .analytics import ACTIVITY_BANK, DEFAULT_ACTIVITIES, load_filtered_df
from .intelligence import (
    compute_learning_gap_radar,
    compute_performance_analytics,
    run_predictive_risk_engine,
)
from .planner import generate_smart_recommendations
from .tracker import compute_improvement_tracker

TEACHER_PROMPTS = [
    "Which competencies are weakest in my class?",
    "Which topics need immediate attention?",
    "Which students or groups need additional support?",
    "Suggest teaching activities for Linear Equations",
    "How has my class performed compared with the previous assessment?",
    "Which interventions are still pending?",
    "What is the attendance rate in my class?",
]

ADMIN_PROMPTS = [
    "Which regions have the largest learning gaps?",
    "Which subjects need more educational resources?",
    "Compare performance across districts and regions",
    "Which competencies require faculty training support?",
    "Which interventions have shown improvement?",
    "Where should additional learning resources be prioritised?",
    "Which students or groups are highest risk?",
]


def get_llm_status() -> dict[str, Any]:
    """Report backend LLM availability without ever exposing secret values."""
    if os.environ.get("OPENAI_API_KEY"):
        return {
            "external_llm_configured": True,
            "provider": "openai",
            "mode_label": "External LLM (OpenAI) + Analytics Grounding",
        }
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return {
            "external_llm_configured": True,
            "provider": "gemini",
            "mode_label": "External LLM (Gemini) + Analytics Grounding",
        }
    return {
        "external_llm_configured": False,
        "provider": "local_analytics",
        "mode_label": "Analytics-Grounded Assistant (Fallback — No External LLM Configured)",
    }


def get_suggested_prompts(role: str) -> list[str]:
    return ADMIN_PROMPTS if role == "admin" else TEACHER_PROMPTS


def _find_mentioned_topic(q_low: str, known_topics: list[str]) -> str | None:
    for t in sorted(known_topics, key=lambda x: -len(x)):
        if t and len(t) >= 4 and t.lower() in q_low:
            return t
    # Partial word match for distinctive topic words
    for t in known_topics:
        words = [w for w in re.split(r"[^a-z0-9]+", t.lower()) if len(w) >= 5 and w not in ("basic", "basics", "analysis", "structure", "usage")]
        if any(w in q_low for w in words):
            return t
    return None


def _find_mentioned_subject(q_low: str, known_subjects: list[str]) -> str | None:
    for s in sorted(known_subjects, key=lambda x: -len(x)):
        if s and s.lower() in q_low:
            return s
    aliases = {"math": "Mathematics", "maths": "Mathematics", "cs": "Computer Science", "bio": "Science", "history": "Social Studies"}
    for k, v in aliases.items():
        if re.search(rf"\b{k}\b", q_low) and v in known_subjects:
            return v
    return None


def _fmt_pct(val: float | None) -> str:
    return f"{val:.1f}%" if val is not None else "N/A"


def _maybe_call_external_llm(question: str, context_text: str, role: str, status: dict[str, Any]) -> str | None:
    """Optionally polish/answer using a configured backend LLM key. Never leaks keys or invents stats."""
    if not status["external_llm_configured"]:
        return None
    sys_prompt = (
        f"You are EDULERT's evidence-grounded educational assistant helping a {role}. "
        "STRICT RULES: Use ONLY numbers and facts present in the provided CONTEXT JSON/summary. "
        "Never invent student names, IDs, attendance, scores, or accuracy metrics. "
        "If data is missing, explicitly say so. Distinguish Actual Data, Model Predictions, and Suggested Templates. "
        "Present faculty training needs gently as possible support opportunities, never blaming teachers. "
        "Keep answers concise, clear, and actionable for non-technical educators."
    )
    try:
        if status["provider"] == "openai":
            api_key = os.environ["OPENAI_API_KEY"]
            model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": f"CONTEXT:\n{context_text}\n\nQUESTION: {question}"},
                    ],
                },
                timeout=20.0,
            )
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"].strip()
        elif status["provider"] == "gemini":
            api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
            model = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
            resp = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": api_key},
                json={
                    "contents": [
                        {
                            "parts": [
                                {"text": f"{sys_prompt}\n\nCONTEXT:\n{context_text}\n\nQUESTION: {question}"}
                            ]
                        }
                    ],
                    "generationConfig": {"temperature": 0.2},
                },
                timeout=20.0,
            )
            if resp.status_code == 200:
                parts = resp.json()["candidates"][0]["content"]["parts"]
                return "".join(p.get("text", "") for p in parts).strip()
    except Exception:
        return None
    return None


def answer_question(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    user: dict[str, Any],
    question: str,
) -> dict[str, Any]:
    """Answer an educator's question strictly grounded in role-scoped database & analytics data."""
    q = (question or "").strip()
    if not q:
        raise ValueError("Question cannot be empty.")
    q_low = q.lower()
    is_admin = user.get("role") == "admin"
    is_demo = dataset.get("source_type") == "demo"
    schema_flags = dataset.get("schema_flags") or {}
    llm_status = get_llm_status()

    # Load strictly role-scoped dataset analytics
    gap_data = compute_learning_gap_radar(conn, dataset, user, filters={})
    if gap_data.get("empty"):
        return {
            "content": "No assessment records are available in your authorised scope for the active dataset.",
            "engine_mode": "analytics_grounded_fallback",
            "mode_label": llm_status["mode_label"],
            "evidence_types": ["Actual Data"],
            "sources": [f"Dataset: {dataset['name']}"],
            "is_demo_data": is_demo,
            "chart": None,
        }

    perf_data = compute_performance_analytics(conn, dataset, user, filters={})
    risk_data = run_predictive_risk_engine(conn, dataset, user, filters={}, model_choice="auto")
    planner_data = generate_smart_recommendations(conn, dataset, user, filters={})
    tracker_data = compute_improvement_tracker(conn, dataset, user, filters={})

    known_topics = [c["topic"] for c in gap_data.get("competencies", [])]
    known_subjects = [s["subject"] for s in gap_data.get("subjects", [])]
    mentioned_topic = _find_mentioned_topic(q_low, known_topics)
    mentioned_subject = _find_mentioned_subject(q_low, known_subjects)

    scope_label = "All regions & schools (Administrator scope)" if is_admin else (
        f"Assigned scope — Schools: {', '.join(user.get('school_ids') or ['All'])}, "
        f"Grades: {', '.join(user.get('grades') or ['All'])}, "
        f"Subjects: {', '.join(user.get('subjects') or ['All'])}"
    )
    demo_prefix = f"> **Data Source:** Legacy Dataset (`{dataset['name']}`)\n\n" if is_demo else f"> **Data Source:** Uploaded dataset (`{dataset['name']}`)\n\n"

    evidence_types: list[str] = ["Actual Data"]
    sources: list[str] = [f"Active Dataset: {dataset['name']} ({scope_label})"]
    chart: dict[str, Any] | None = None
    reply_lines: list[str] = []

    # 1. UNAVAILABLE DATA GUARD (Attendance, socio-economic, unrecorded fields)
    unavailable_hit = []
    if any(w in q_low for w in ("attendance", "absent", "present", "truancy")):
        unavailable_hit.append("attendance")
    if any(w in q_low for w in ("income", "salary", "parent", "household", "socioeconomic", "fee", "fees", "meals")):
        unavailable_hit.append("socio-economic / household information")
    if "gender" in q_low and not schema_flags.get("has_gender"):
        unavailable_hit.append("gender")
    if any(w in q_low for w in ("blame teacher", "worst teacher", "fire teacher", "bad teacher")):
        unavailable_hit.append("individual teacher performance ratings")

    if unavailable_hit:
        reply_lines.append(
            f"I cannot provide **{', '.join(unavailable_hit)}** because this information is **not available** in the active dataset (`{dataset['name']}`)."
        )
        reply_lines.append(
            "EDULERT never invents missing attendance, demographic, or teacher-evaluation records."
        )
        if "individual teacher performance ratings" in unavailable_hit:
            reply_lines.append(
                "Note: EDULERT's Faculty Training Alerts only highlight **possible curriculum/resource support needs** where many learners struggle with the same competency — they do not measure or blame individual teachers."
            )
        reply_lines.append(
            f"**What IS available in your scope:** {perf_data['compatibility']['record_count']:,} assessment records covering "
            f"{len(known_subjects)} subject(s), {len(known_topics)} competency/topic area(s), and an overall normalized average of **{perf_data['overall_avg']}%**."
        )
        sources.append("Schema & Data Completeness Check")

    # 2. REGION / DISTRICT COMPARISON & RESOURCE PRIORITISATION
    elif any(w in q_low for w in ("region", "district", "block", "geography", "compare across")):
        if not is_admin:
            reply_lines.append(
                "**Access Scope Notice:** Regional and cross-district comparisons are restricted to **Administrator** accounts. "
                "Below is the performance summary strictly within your authorised classes:"
            )
            for s in gap_data["subjects"][:5]:
                reply_lines.append(f"- **{s['subject']}**: {s['avg_score']}% avg ({s['struggling_pct']}% struggling, {s['severity']} gap)")
            sources.append("Role-Based Access Control (Teacher Scope)")
        elif not perf_data.get("by_region"):
            reply_lines.append(
                "The active dataset does **not** include a Region/District/Block column, so geographic comparisons cannot be calculated."
            )
            sources.append("Performance Analytics — Schema Check")
        else:
            regs_asc = sorted(perf_data["by_region"], key=lambda r: r["avg_score"])
            reply_lines.append("**Regional / District Performance Comparison** (lowest to highest average):")
            for r in regs_asc:
                td = f" (trend: {'+' if r['trend_delta'] > 0 else ''}{r['trend_delta']} pts)" if r["trend_delta"] is not None else ""
                reply_lines.append(
                    f"- **{r['region']}**: **{r['avg_score']}%** avg · {r['proficiency_rate']}% proficient · "
                    f"**{r['struggling_pct']}%** below proficiency ({r['records']:,} records){td}"
                )
            weak_reg = regs_asc[0]
            reply_lines.append(
                f"\n**Priority Recommendation:** **{weak_reg['region']}** has the largest overall gap "
                f"(**{weak_reg['avg_score']}%** avg, **{weak_reg['struggling_pct']}%** struggling). "
                "Consider directing additional learning materials and faculty support workshops here first."
            )
            if risk_data.get("regional_risk"):
                top_rr = risk_data["regional_risk"][0]
                reply_lines.append(
                    f"**Risk Concentration ({'ML' if risk_data['ml_used'] else 'Rule-Based'}):** "
                    f"**{top_rr['region']}** also has the highest share at predicted risk (**{top_rr['high_risk_pct']}%**, avg risk probability {top_rr['avg_risk_prob']}%)."
                )
                evidence_types.append("Model Prediction" if risk_data["ml_used"] else "Rule-Based Estimate")
            evidence_types.append("Suggested Action")
            sources.append("Performance Analytics & Predictive Risk Lab")
            chart = {
                "type": "grouped_bar",
                "title": "Regional Average vs. Struggling Share (%)",
                "labels": [r["region"] for r in regs_asc],
                "datasets": [
                    {"label": "Avg Score %", "data": [r["avg_score"] for r in regs_asc], "color": "#2563eb"},
                    {"label": "Struggling %", "data": [r["struggling_pct"] for r in regs_asc], "color": "#dc2626"},
                ],
            }

    # 3. FACULTY TRAINING SUPPORT NEEDS (non-blaming!)
    elif any(w in q_low for w in ("faculty", "teacher training", "professional development", "workshop", "pd ")):
        alerts = planner_data.get("faculty_alerts", [])
        if not alerts:
            reply_lines.append(
                "No class-wide faculty support alerts are currently triggered under the ≥45% struggling threshold within your scope."
            )
        else:
            reply_lines.append(
                "**Possible Faculty Support & Professional Development Opportunities** "
                "*(Note: These indicate shared curriculum/pacing support needs — NOT poor individual teacher performance):*"
            )
            for a in alerts[:6]:
                reply_lines.append(
                    f"- **{a['school_name']} · {a['grade']} — {a['subject']}: {a['topic']}** [{a['priority']}] — "
                    f"**{a['struggling_pct']}%** struggling ({a['struggling_count']}/{a['learner_count']} {a['unit_label']}, avg {a['avg_score']}%). "
                    f"Suggested PD: *{a['recommended_module']}*"
                )
            evidence_types.append("Suggested Template")
            sources.append("Smart Intervention Planner — Faculty Support Alerts")
            chart = {
                "type": "horizontal_bar",
                "title": "Top Class-Wide Struggling Share (%)",
                "labels": [f"{a['grade']} {a['topic']} ({a['school_id'] or a['school_name'][:6]})" for a in alerts[:6]],
                "values": [a["struggling_pct"] for a in alerts[:6]],
                "unit": "%",
                "color": "#dc2626",
            }

    # 4. INTERVENTIONS SHOWING IMPROVEMENT / EFFECTIVENESS
    elif any(w in q_low for w in ("improvement", "improved", "effective", "before and after", "follow-up", "followup", "worked")):
        sm = tracker_data["summary"]
        reply_lines.append(
            f"**Learning Improvement Summary** (observed before-and-after changes across {sm['total_interventions']} tracked intervention(s)):"
        )
        reply_lines.append(f"- Completed: **{sm['completed_count']}** · With follow-up scores: **{sm['with_followup_count']}** · Awaiting follow-up: **{sm['missing_followup_count']}**")
        if sm["avg_observed_change_pts"] is not None:
            reply_lines.append(
                f"- Average observed change: **{sm['avg_baseline_pct']}% → {sm['avg_followup_pct']}%** "
                f"(**{'+' if sm['avg_observed_change_pts'] > 0 else ''}{sm['avg_observed_change_pts']} percentage points**)"
            )
            reply_lines.append(
                f"- Outcomes: **{sm['improved_count']}** improved, **{sm['unchanged_count']}** unchanged, **{sm['declined_count']}** declined."
            )
            if tracker_data["improved_competencies"]:
                reply_lines.append("\n**Competencies showing positive observed change:**")
                for c in tracker_data["improved_competencies"][:5]:
                    reply_lines.append(
                        f"- **{c['topic']}** ({c['subject']}): {c['avg_baseline']}% → **{c['avg_followup']}%** "
                        f"(**+{c['avg_change_pts']} pts**, n={c['paired_count']})"
                    )
            top_paired = [x for x in tracker_data["interventions"] if x["has_pair"]][:6]
            if top_paired:
                chart = {
                    "type": "grouped_bar",
                    "title": "Before vs. After Intervention Scores (%)",
                    "labels": [x["topic"] or x["target_label"][:14] for x in top_paired],
                    "datasets": [
                        {"label": "Baseline %", "data": [x["baseline_pct"] for x in top_paired], "color": "#94a3b8"},
                        {"label": "Follow-Up %", "data": [x["followup_pct"] for x in top_paired], "color": "#0d9488"},
                    ],
                }
        else:
            reply_lines.append("No paired baseline + follow-up assessment records exist yet. Upload or record follow-up scores in the **Improvement Tracker**.")
        reply_lines.append(
            "\n*Important:* Observed score changes are descriptive before-and-after comparisons and do **not** prove causation without a controlled evaluation design."
        )
        sources.append("Learning Improvement Tracker")

    # 5. PENDING / ACTIVE INTERVENTIONS
    elif any(w in q_low for w in ("pending", "in progress", "active intervention", "due", "planned intervention", "which interventions")):
        int_rows = tracker_data["interventions"]
        pending = [i for i in int_rows if i["status"] != "completed"]
        if not pending:
            reply_lines.append("There are **no pending or in-progress interventions** currently saved in your scope.")
        else:
            reply_lines.append(f"**{len(pending)} Pending / In-Progress Intervention(s)** in your scope:")
            for i in pending[:8]:
                st_lbl = "Pending" if i["status"] == "planned" else "In Progress"
                due_txt = f" · Due: {i['due_date']}" if i.get("due_date") else ""
                reply_lines.append(
                    f"- [{i.get('priority') or 'Medium'}] **{i['activity_title']}** — {i['target_label']} "
                    f"({i.get('subject') or 'General'}: {i.get('topic') or 'General'}) · Status: **{st_lbl}**{due_txt}"
                )
        sources.append("Interventions Database & Smart Planner")

    # 6. SUGGEST TEACHING ACTIVITIES FOR A TOPIC
    elif any(w in q_low for w in ("suggest", "activity", "activities", "remedial", "how to teach", "exercise", "lesson", "materials")):
        topic_match = mentioned_topic or (gap_data["competencies"][0]["topic"] if gap_data["competencies"] else None)
        comp_info = next((c for c in gap_data["competencies"] if c["topic"] == topic_match), None)
        subj = comp_info["subject"] if comp_info else (mentioned_subject or "Mathematics")
        acts = (ACTIVITY_BANK.get(subj, {}) or {}).get(topic_match or "", DEFAULT_ACTIVITIES[:3])
        if comp_info:
            reply_lines.append(
                f"**Measured Context for '{topic_match}' ({subj}):** Average **{comp_info['avg_score']}%**, "
                f"**{comp_info['struggling_count']}/{comp_info['unit_count']} {gap_data['unit_label']} ({comp_info['struggling_pct']}%)** below proficiency "
                f"— Gap severity: **{comp_info['severity']}**."
            )
        reply_lines.append(f"\n**Suggested Teaching Activities for {topic_match or subj}** *(Instructional Template — adapt to your learners)*:")
        for a in acts:
            reply_lines.append(f"- {a}")
        matching_rec = next((r for r in planner_data["recommendations"] if r["topic"] == topic_match), None)
        if matching_rec:
            reply_lines.append(f"\n- **Revision Materials:** {matching_rec['revision_materials']}")
            reply_lines.append(f"- **Practice Exercises:** {matching_rec['practice_exercises']}")
            reply_lines.append(f"- **Suggested Extra Sessions:** {matching_rec['remedial_sessions']}")
        evidence_types.append("Suggested Template")
        sources.append("Learning Gap Radar & Instructional Template Bank")

    # 7. WHY IS A COMPETENCY / TOPIC HIGH RISK?
    elif ("why" in q_low and (mentioned_topic or mentioned_subject or "risk" in q_low or "flagged" in q_low or "high" in q_low)):
        target_c = None
        if mentioned_topic:
            target_c = next((c for c in gap_data["competencies"] if c["topic"] == mentioned_topic), None)
        if not target_c and mentioned_subject:
            target_c = next((c for c in gap_data["competencies"] if c["subject"] == mentioned_subject), None)
        if not target_c and gap_data["competencies"]:
            target_c = gap_data["competencies"][0]
        if target_c:
            td = f"trend of {'+' if target_c['trend_delta'] > 0 else ''}{target_c['trend_delta']} pts ({target_c['trend_label']})" if target_c["trend_delta"] is not None else "no date trend available"
            reply_lines.append(f"**Why '{target_c['topic']}' ({target_c['subject']}) is Classified as {target_c['severity']}:**")
            reply_lines.append(f"- Average score: **{target_c['avg_score']}%** (median: {target_c['median_score']}%, spread σ={target_c['std_dev']})")
            reply_lines.append(f"- Below proficiency (<{gap_data['proficiency_threshold']:.0f}%): **{target_c['struggling_count']} of {target_c['unit_count']} {gap_data['unit_label']} ({target_c['struggling_pct']}%)**")
            reply_lines.append(f"- Historical pattern: {td}")
            localized = [r for r in planner_data["recommendations"] if r["topic"] == target_c["topic"] and r["priority"] in ("Critical", "High")]
            if localized:
                reply_lines.append(f"- **Localized hotspots:** {len(localized)} class/school cohort(s) are at Critical/High priority — worst: **{localized[0]['school_name']} · {localized[0]['grade']}** ({localized[0]['avg_score']}% avg, {localized[0]['struggling_pct']}% struggling).")
            sources.append("Learning Gap Radar & Why-Risk Evidence Engine")
            if localized:
                chart = {
                    "type": "horizontal_bar",
                    "title": f"Lowest Class Averages in {target_c['topic']} (%)",
                    "labels": [f"{r['grade']} ({r['school_id'] or r['school_name'][:8]})" for r in localized[:6]],
                    "values": [r["avg_score"] for r in localized[:6]],
                    "unit": "%",
                }
        else:
            reply_lines.append("No matching competency data found in your authorised scope.")

    # 8. STUDENTS OR GROUPS NEEDING ADDITIONAL SUPPORT / RISK
    elif any(w in q_low for w in ("student", "learner", "at risk", "at-risk", "high risk", "who needs", "additional support", "struggling")):
        ents = [e for e in risk_data["entities"] if e["risk_level"] in ("High Risk", "Watchlist")][:8]
        is_ml = risk_data["ml_used"]
        method_tag = f"ML Probability ({risk_data['selected_label']})" if is_ml else "Rule-Based Baseline Estimate"
        evidence_types.append("Model Prediction" if is_ml else "Rule-Based Estimate")
        reply_lines.append(
            f"**Top {risk_data['granularity'].title()}s Needing Additional Support** "
            f"*(Method: {method_tag} — High Risk: **{risk_data['counts']['high_risk']}**, Watchlist: **{risk_data['counts']['watchlist']}**, On Track: **{risk_data['counts']['on_track']}**)*:"
        )
        if not ents:
            reply_lines.append("No learners or groups are currently flagged as High Risk or Watchlist in your scope.")
        else:
            for e in ents:
                reasons = "; ".join(ev["label"] for ev in e["evidence"][:3])
                reply_lines.append(
                    f"- **{e['label']}** ({e['grade']}, {e['school_name']}) — **{e['risk_probability']}%** risk ({e['risk_level']}) · "
                    f"Avg **{e['current_avg']}%** (weakest: *{e['weakest_topic']}*) · Evidence: {reasons}"
                )
        if not is_ml and risk_data.get("fallback_reason"):
            reply_lines.append(f"\n*Note:* {risk_data['fallback_reason']}")
        sources.append("Predictive Risk Lab")
        chart = {
            "type": "doughnut",
            "title": "Risk Distribution",
            "labels": ["High Risk", "Watchlist", "On Track"],
            "values": [risk_data["counts"]["high_risk"], risk_data["counts"]["watchlist"], risk_data["counts"]["on_track"]],
        }

    # 9. SUBJECTS NEEDING MORE RESOURCES / PRIORITISATION
    elif any(w in q_low for w in ("resource", "prioritise", "prioritize", "which subject", "weakest subject", "allocate")):
        subjs = sorted(gap_data["subjects"], key=lambda s: (s["avg_score"], -s["struggling_pct"]))
        reply_lines.append("**Subjects Ranked by Resource & Support Priority** (weakest first):")
        for s in subjs:
            td = f" · trend {'+' if s['trend_delta'] > 0 else ''}{s['trend_delta']} pts" if s["trend_delta"] is not None else ""
            reply_lines.append(
                f"- **{s['subject']}** [{s['severity']}] — **{s['avg_score']}%** avg · "
                f"**{s['struggling_count']}/{s['unit_count']} {gap_data['unit_label']} ({s['struggling_pct']}%)** struggling{td}"
            )
        if subjs:
            reply_lines.append(
                f"\n**Priority Recommendation:** Focus additional resources and remedial materials on **{subjs[0]['subject']}** "
                f"(and the lowest-scoring topics inside it: {', '.join(c['topic'] for c in gap_data['competencies'] if c['subject'] == subjs[0]['subject'])[:60]})."
            )
        evidence_types.append("Suggested Action")
        sources.append("Learning Gap Radar")
        chart = {
            "type": "horizontal_bar",
            "title": "Subject Average Scores (%)",
            "labels": [s["subject"] for s in subjs],
            "values": [s["avg_score"] for s in subjs],
            "unit": "%",
        }

    # 10. PERFORMANCE VS PREVIOUS ASSESSMENT / TREND
    elif any(w in q_low for w in ("previous assessment", "last assessment", "trend", "over time", "compared with", "how has my class", "how did")):
        series = perf_data.get("by_assessment", [])
        if len(series) < 2:
            reply_lines.append("There are fewer than two dated assessment periods in your active scope, so period-over-period comparison cannot be computed.")
        else:
            prev, curr = series[-2], series[-1]
            diff = round(curr["avg_score"] - prev["avg_score"], 1)
            prof_diff = round(curr["proficiency_rate"] - prev["proficiency_rate"], 1)
            direction = "improved" if diff > 0 else ("declined" if diff < 0 else "remained flat")
            reply_lines.append(
                f"**Latest vs. Previous Assessment Comparison:** Performance **{direction}** by "
                f"**{'+' if diff > 0 else ''}{diff} percentage points**:"
            )
            reply_lines.append(f"- Previous (*{prev['label']}*, {prev['date']}): **{prev['avg_score']}%** avg ({prev['proficiency_rate']}% proficient)")
            reply_lines.append(f"- Latest (*{curr['label']}*, {curr['date']}): **{curr['avg_score']}%** avg ({curr['proficiency_rate']}% proficient, {'+' if prof_diff > 0 else ''}{prof_diff}% proficiency shift)")
            if perf_data["declining"]:
                top_dec = perf_data["declining"][0]
                reply_lines.append(f"- Largest declining segment overall: **{top_dec['name']}** ({top_dec['dimension']}, **{top_dec['trend_delta']} pts**)")
            if perf_data["improving"]:
                top_imp = perf_data["improving"][0]
                reply_lines.append(f"- Largest improving segment overall: **{top_imp['name']}** ({top_imp['dimension']}, **+{top_imp['trend_delta']} pts**)")
            chart = {
                "type": "line",
                "title": "Historical Assessment Average (%)",
                "labels": [p["label"] for p in series],
                "values": [p["avg_score"] for p in series],
            }
        sources.append("Performance Analytics")

    # 11. DEFAULT / WEAKEST COMPETENCIES & TOPICS
    else:
        comps = gap_data["competencies"][:6]
        reply_lines.append(
            f"**Weakest Competencies in Your Scope** (overall average **{perf_data['overall_avg']}%**, "
            f"proficiency **{perf_data['proficiency_rate']}%**):"
        )
        for c in comps:
            reply_lines.append(
                f"- **{c['topic']}** ({c['subject']}) [{c['severity']}] — **{c['avg_score']}%** avg · "
                f"**{c['struggling_count']}/{c['unit_count']} {gap_data['unit_label']} ({c['struggling_pct']}%)** below {gap_data['proficiency_threshold']:.0f}%"
            )
        # Highlight localized school/grade bottlenecks (important when district averages smooth out pockets!)
        top_loc = [r for r in planner_data["recommendations"] if r["priority"] in ("Critical", "High")][:3]
        if top_loc:
            reply_lines.append("\n**Most Urgent Localized Class Gaps:**")
            for loc in top_loc:
                reply_lines.append(f"- [{loc['priority']}] **{loc['school_name']} · {loc['grade']} — {loc['subject']}: {loc['topic']}** ({loc['avg_score']}% avg, {loc['struggling_pct']}% struggling)")
        if gap_data["compatibility"].get("unique_max_marks") and len(gap_data["compatibility"]["unique_max_marks"]) > 1:
            reply_lines.append("\n*Data Quality Note:* Assessments use mixed max-marks scales; all scores are normalized to percentages (%) for fair comparison.")
        sources.append("Learning Gap Radar & Smart Intervention Planner")
        chart = {
            "type": "horizontal_bar",
            "title": "Weakest Competencies (Avg Score %)",
            "labels": [f"{c['topic']} ({c['subject'][:4]})" for c in comps],
            "values": [c["avg_score"] for c in comps],
            "unit": "%",
        }

    grounded_answer = "\n".join(reply_lines)

    # Optional external LLM pass (strictly grounded on the verified summary above)
    engine_mode = "analytics_grounded_fallback"
    llm_answer = _maybe_call_external_llm(q, grounded_answer, user.get("role", "teacher"), llm_status)
    if llm_answer:
        final_text = demo_prefix + llm_answer
        engine_mode = f"llm_{llm_status['provider']}"
        mode_label = llm_status["mode_label"]
    else:
        final_text = demo_prefix + grounded_answer
        mode_label = "Analytics-Grounded Assistant (Fallback — No External LLM Configured)" if not llm_status["external_llm_configured"] else "Analytics-Grounded Assistant (LLM Fallback)"

    return {
        "content": final_text,
        "engine_mode": engine_mode,
        "mode_label": mode_label,
        "evidence_types": list(dict.fromkeys(evidence_types)),
        "sources": sources,
        "is_demo_data": is_demo,
        "chart": chart,
    }
