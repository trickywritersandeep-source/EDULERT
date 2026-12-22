"""Phase 4: Smart Intervention Planner & Supportive Faculty Training Alert Engine.

Honesty principles:
- Every learning gap, affected learner list, and priority level comes directly from actual
  stored assessment analytics (Learning Gap Radar / filtered dataset).
- Pedagogical activity text (revision materials, practice exercises, extra sessions) is
  explicitly labeled as a suggested instructional template matched to the detected topic.
- Faculty Training Alerts are framed strictly as possible curriculum/support opportunities,
  never as blame or evidence of poor individual teacher performance.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from .analytics import ACTIVITY_BANK, DEFAULT_ACTIVITIES, FACULTY_MODULE_BANK, load_filtered_df

PRIORITY_GUIDES: dict[str, dict[str, str]] = {
    "Critical": {
        "label": "Critical",
        "action": "Immediate attention recommended",
        "description": "Avg score < 42% or ≥ 60% struggling below proficiency.",
    },
    "High": {
        "label": "High",
        "action": "Early intervention recommended",
        "description": "Avg score < 52% or ≥ 42% struggling below proficiency.",
    },
    "Medium": {
        "label": "Medium",
        "action": "Monitor and support",
        "description": "Avg score < 64% or ≥ 25% struggling below proficiency.",
    },
    "Low": {
        "label": "Low",
        "action": "Continue regular monitoring",
        "description": "Majority of learners meet or exceed proficiency.",
    },
}

RESOURCE_TEMPLATES: dict[str, dict[str, str]] = {
    "Mathematics": {
        "revision_materials": "Visual concept anchor chart, worked-example step cards, and error-analysis summary sheet.",
        "practice_exercises": "Tiered 10-question practice set (4 visual/guided, 4 independent, 2 word-problem applications).",
        "strategy_type": "Small-Group Remedial",
    },
    "Science": {
        "revision_materials": "Labeled diagram organizer, key-formula reference card, and misconception-vs-fact sheet.",
        "practice_exercises": "Predict-Observe-Explain worksheet, scenario matching cards, and 5-item exit ticket.",
        "strategy_type": "Concept Visual Lab",
    },
    "English": {
        "revision_materials": "Annotated exemplar paragraph, graphic organizer template, and vocabulary Frayer cards.",
        "practice_exercises": "Short chunked reading with margin prompts, sentence-repair drill, and structured draft revision.",
        "strategy_type": "Scaffolded Practice",
    },
    "Social Studies": {
        "revision_materials": "Visual timeline strip, cause-effect flow diagram, and key-term comparison chart.",
        "practice_exercises": "Primary-source observation prompt (See/Think/Wonder), map-reading relay, and short-response check.",
        "strategy_type": "Guided Discussion Clinic",
    },
    "Computer Science": {
        "revision_materials": "Step-by-step flowchart cheat sheet, trace-table template, and common-bugs checklist.",
        "practice_exercises": "Unplugged Parsons reordering puzzle, dry-run tracing exercise, and guided debugging task.",
        "strategy_type": "Scaffolded Practice",
    },
}


def _priority_from_metrics(avg_score: float, struggling_pct: float) -> str:
    if avg_score < 42.0 or struggling_pct >= 60.0:
        return "Critical"
    if avg_score < 52.0 or struggling_pct >= 42.0:
        return "High"
    if avg_score < 64.0 or struggling_pct >= 25.0:
        return "Medium"
    return "Low"


def _recommended_sessions(priority: str) -> str:
    if priority == "Critical":
        return "3 extra 30-min remedial sessions/week for 3 weeks + diagnostic recheck."
    if priority == "High":
        return "2 extra 30-min small-group sessions/week for 2–3 weeks."
    if priority == "Medium":
        return "1 extra 25-min reinforcement clinic/week for 2 weeks."
    return "Regular classroom pacing with brief 10-min spiral review."


def _pick_activity(subject: str, topic: str) -> str:
    if subject in ACTIVITY_BANK:
        tmap = ACTIVITY_BANK[subject]
        if topic in tmap and tmap[topic]:
            return tmap[topic][0]
        first = next(iter(tmap.values()), None)
        if first:
            return first[0]
    return DEFAULT_ACTIVITIES[0]


def _pick_resources(subject: str) -> dict[str, str]:
    return RESOURCE_TEMPLATES.get(
        subject,
        {
            "revision_materials": "Concise visual concept summary, worked example sheet, and key-term glossary.",
            "practice_exercises": "Scaffolded 3-level practice worksheet paired with a low-stakes 5-item exit ticket.",
            "strategy_type": "Targeted Tutoring",
        },
    )


def generate_smart_recommendations(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    user: dict[str, Any],
    filters: dict[str, Any] | None = None,
    proficiency_threshold: float = 50.0,
    include_rejected: bool = False,
) -> dict[str, Any]:
    """Generate analytics-backed intervention recommendations & supportive faculty alerts."""
    is_admin = user.get("role") == "admin"
    schema_flags = dataset["schema_flags"]
    filters = filters or {}

    df = load_filtered_df(
        conn,
        dataset["id"],
        user=user,
        filters=filters,
        respect_teacher_scope=not is_admin,
    )
    if df.empty:
        return {
            "empty": True,
            "message": "No assessment records match the current filters.",
            "recommendations": [],
            "faculty_alerts": [],
            "priority_guides": PRIORITY_GUIDES,
        }

    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    unit_label = "learners" if has_student_id else "assessment records"

    # Fetch existing accepted plans & rejected keys for this dataset
    existing_ints = conn.execute(
        "SELECT id, recommendation_key, status FROM interventions WHERE dataset_id = ? AND recommendation_key IS NOT NULL",
        (dataset["id"],),
    ).fetchall()
    accepted_map = {r["recommendation_key"]: {"id": r["id"], "status": r["status"]} for r in existing_ints}

    rej_rows = conn.execute(
        """
        SELECT recommendation_key, reason, created_at FROM rejected_recommendations
        WHERE dataset_id = ? AND (LOWER(rejected_by_email) = LOWER(?) OR ? = 1)
        """,
        (dataset["id"], user.get("email", ""), 1 if is_admin else 0),
    ).fetchall()
    rejected_map = {r["recommendation_key"]: {"reason": r["reason"], "created_at": r["created_at"]} for r in rej_rows}

    # Existing scheduled faculty training plans
    ft_rows = conn.execute(
        "SELECT * FROM faculty_training WHERE dataset_id = ?",
        (dataset["id"],),
    ).fetchall()
    ft_lookup = {
        (r["school_id"] or r["school_name"], r["grade"], r["subject"], r["topic"]): dict(r)
        for r in ft_rows
    }

    today = datetime.now(timezone.utc).date()
    group_cols = ["region_display", "school_id", "school_display", "grade_display", "subject_display", "topic_display"]

    recommendations: list[dict[str, Any]] = []
    faculty_alerts: list[dict[str, Any]] = []
    priority_filter = filters.get("priority") or "all"

    for key, sub in df.groupby(group_cols, dropna=False):
        region, school_id, school_name, grade, subject, topic = key
        sid_clean = None if (school_id is None or str(school_id) == "nan") else str(school_id)
        avg_score = round(float(sub["percentage"].mean()), 1)

        if has_student_id:
            per_learner = sub.dropna(subset=["student_id"]).groupby("student_id")["percentage"].mean()
            unit_count = int(len(per_learner))
            if unit_count == 0:
                continue
            low_series = per_learner[per_learner < proficiency_threshold].sort_values()
            struggling_count = int(len(low_series))
            affected_learners = [
                {"student_id": str(sid), "avg_score": round(float(val), 1)}
                for sid, val in low_series.head(10).items()
            ]
        else:
            unit_count = int(len(sub))
            struggling_count = int((sub["percentage"] < proficiency_threshold).sum())
            affected_learners = []

        struggling_pct = round((struggling_count / unit_count) * 100.0, 1) if unit_count else 0.0
        priority = _priority_from_metrics(avg_score, struggling_pct)

        # Skip healthy Low-priority rows when recommending active interventions unless explicitly requested
        if priority == "Low" and struggling_count == 0:
            continue

        if priority_filter != "all" and priority.lower() != priority_filter.lower():
            continue

        rec_key = f"{sid_clean or school_name}|{grade}|{subject}|{topic}"
        is_accepted = rec_key in accepted_map
        is_rejected = rec_key in rejected_map

        if is_rejected and not include_rejected:
            continue

        res_tpl = _pick_resources(str(subject))
        activity = _pick_activity(str(subject), str(topic))
        sessions = _recommended_sessions(priority)
        days_span = 14 if priority == "Critical" else (21 if priority == "High" else 28)

        gap_summary = (
            f"{avg_score}% avg · {struggling_count} of {unit_count} {unit_label} ({struggling_pct}%) "
            f"below {proficiency_threshold:.0f}% proficiency in {topic}"
        )

        rec_status = "accepted" if is_accepted else ("rejected" if is_rejected else "suggested")

        recommendations.append(
            {
                "recommendation_key": rec_key,
                "title": f"{topic} Support Plan — {grade} ({subject})",
                "target_label": f"{grade} — {school_name} ({subject})",
                "target_type": "class" if struggling_pct >= 40 or not has_student_id else "group",
                "region": str(region),
                "school_id": sid_clean,
                "school_name": str(school_name),
                "grade": str(grade),
                "subject": str(subject),
                "topic": str(topic),
                "avg_score": avg_score,
                "unit_count": unit_count,
                "unit_label": unit_label,
                "struggling_count": struggling_count,
                "struggling_pct": struggling_pct,
                "affected_learners": affected_learners,
                "learning_gap": gap_summary,
                "priority": priority,
                "priority_action": PRIORITY_GUIDES[priority]["action"],
                "recommended_activity": activity,
                "strategy_type": res_tpl["strategy_type"],
                "revision_materials": res_tpl["revision_materials"],
                "practice_exercises": res_tpl["practice_exercises"],
                "remedial_sessions": sessions,
                "suggested_start_date": today.isoformat(),
                "suggested_due_date": (today + timedelta(days=days_span)).isoformat(),
                "content_label": "Suggested instructional template matched to measured analytics gap",
                "status": rec_status,
                "accepted_intervention": accepted_map.get(rec_key),
                "rejected_info": rejected_map.get(rec_key),
            }
        )

        # Build respectful, non-blaming Faculty Support Alert when a large share struggles together
        if unit_count >= 4 and struggling_pct >= 45.0:
            module = FACULTY_MODULE_BANK.get(
                str(subject),
                "Differentiated Instruction & Diagnostic Reteaching Clinic",
            )
            matched_ft = ft_lookup.get((sid_clean or str(school_name), str(grade), str(subject), str(topic)))
            faculty_alerts.append(
                {
                    "alert_key": rec_key,
                    "region": str(region),
                    "school_id": sid_clean,
                    "school_name": str(school_name),
                    "grade": str(grade),
                    "subject": str(subject),
                    "topic": str(topic),
                    "avg_score": avg_score,
                    "learner_count": unit_count,
                    "unit_label": unit_label,
                    "struggling_count": struggling_count,
                    "struggling_pct": struggling_pct,
                    "priority": priority,
                    "recommended_module": f"{module} — Focus: {topic}",
                    "support_rationale": (
                        f"{struggling_count} of {unit_count} {unit_label} ({struggling_pct}%) scored below {proficiency_threshold:.0f}% "
                        f"on '{topic}'. When many learners encounter difficulty with the same competency at once, "
                        "it often signals a curriculum pacing, prerequisite-concept, or resource opportunity — "
                        "shared professional learning and teaching aids can help support the entire class."
                    ),
                    "non_blame_note": "Possible support need only — not evidence of poor individual teacher performance.",
                    "training_plan": matched_ft,
                }
            )

    pr_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    recommendations.sort(key=lambda r: (0 if r["status"] == "suggested" else 1, pr_rank[r["priority"]], -r["struggling_pct"], r["avg_score"]))
    faculty_alerts.sort(key=lambda a: (pr_rank[a["priority"]], -a["struggling_pct"], a["avg_score"]))

    by_priority = {
        k: sum(1 for r in recommendations if r["priority"] == k and r["status"] == "suggested")
        for k in ("Critical", "High", "Medium", "Low")
    }

    return {
        "empty": False,
        "dataset": {
            "id": dataset["id"],
            "name": dataset["name"],
            "source_type": dataset["source_type"],
        },
        "unit_label": unit_label,
        "has_student_id": has_student_id,
        "proficiency_threshold": proficiency_threshold,
        "priority_guides": PRIORITY_GUIDES,
        "by_priority": by_priority,
        "total_suggested": sum(by_priority.values()),
        "total_accepted": sum(1 for r in recommendations if r["status"] == "accepted"),
        "total_rejected": len(rejected_map),
        "recommendations": recommendations[:80],
        "recommendations_total": len(recommendations),
        "faculty_alerts": faculty_alerts[:40],
        "faculty_alerts_total": len(faculty_alerts),
    }
