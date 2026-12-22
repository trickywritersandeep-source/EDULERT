"""Phase 5: Learning Improvement Tracker & Follow-Up Assessment Importer.

Scientific honesty principles:
- Reports before-and-after differences strictly as OBSERVED changes, never claiming causation.
- Never invents missing follow-up assessments or marks.
- Normalizes marks to percentages (%) whenever max_marks differ and explicitly flags
  incompatible assessment scales so raw marks are never misleadingly subtracted.
"""

from __future__ import annotations

import csv
import io
import sqlite3
from typing import Any

import numpy as np
import pandas as pd

from .analytics import parse_tabular_file
from .database import utc_now


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if s == "" or s.lower() in ("nan", "none", "null", "n/a"):
        return None
    try:
        f = float(s)
        return None if np.isnan(f) else f
    except Exception:
        return None


def _compute_row_metrics(r: dict[str, Any]) -> dict[str, Any]:
    """Compute normalized % scores, percentage-point gain, and marks gain (only when scales match)."""
    b_marks = r.get("baseline_marks")
    b_max = r.get("baseline_max_marks")
    f_marks = r.get("followup_marks")
    f_max = r.get("followup_max_marks")

    # Derive percentage from marks/max_marks if provided, else use stored baseline_score/followup_score
    if b_marks is not None and b_max is not None and b_max > 0:
        b_pct = round((float(b_marks) / float(b_max)) * 100.0, 1)
    elif r.get("baseline_score") is not None:
        b_pct = round(float(r["baseline_score"]), 1)
    else:
        b_pct = None

    if f_marks is not None and f_max is not None and f_max > 0:
        f_pct = round((float(f_marks) / float(f_max)) * 100.0, 1)
    elif r.get("followup_score") is not None:
        f_pct = round(float(r["followup_score"]), 1)
    else:
        f_pct = None

    has_followup = f_pct is not None
    has_pair = b_pct is not None and f_pct is not None

    pct_gain = round(f_pct - b_pct, 1) if has_pair else None

    # Only compute raw marks gain when both assessments have matching positive max_marks
    marks_gain = None
    scale_warning = None
    if b_marks is not None and f_marks is not None and b_max is not None and f_max is not None:
        if abs(float(b_max) - float(f_max)) < 1e-6:
            marks_gain = round(float(f_marks) - float(b_marks), 1)
        else:
            scale_warning = f"Scale mismatch (baseline out of {b_max:g}, follow-up out of {f_max:g}) — compared using normalized percentage points only."

    if not has_followup:
        outcome_label = "Awaiting Follow-up"
    elif not has_pair:
        outcome_label = "Missing Baseline"
    elif pct_gain >= 5.0:
        outcome_label = "Improved"
    elif pct_gain <= -3.0:
        outcome_label = "Declined"
    else:
        outcome_label = "Stable"

    return {
        **r,
        "baseline_pct": b_pct,
        "followup_pct": f_pct,
        "pct_point_gain": pct_gain,
        "marks_gain": marks_gain,
        "scale_warning": scale_warning,
        "has_followup": has_followup,
        "has_pair": has_pair,
        "outcome_label": outcome_label,
    }


def compute_improvement_tracker(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    user: dict[str, Any],
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute Learning Improvement Tracker metrics & effectiveness dashboards."""
    filters = filters or {}
    sql = "SELECT * FROM interventions WHERE dataset_id = ?"
    params: list[Any] = [dataset["id"]]

    if user["role"] == "teacher" and user.get("school_ids"):
        ph = ",".join("?" for _ in user["school_ids"])
        sql += f" AND (school_id IN ({ph}) OR LOWER(assigned_email) = LOWER(?))"
        params.extend(user["school_ids"])
        params.append(user["email"])

    for col in ("grade", "subject", "topic", "region", "school_id"):
        val = filters.get(col)
        if val and val != "all":
            sql += f" AND {col} = ?"
            params.append(val)

    sql += " ORDER BY updated_at DESC, id DESC"
    raw_rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    items = [_compute_row_metrics(r) for r in raw_rows]

    paired = [x for x in items if x["has_pair"]]
    with_followup = [x for x in items if x["has_followup"]]
    missing_followup = [x for x in items if not x["has_followup"]]
    completed = [x for x in items if x["status"] == "completed"]
    improved = [x for x in paired if x["pct_point_gain"] > 0]
    declined = [x for x in paired if x["pct_point_gain"] < 0]
    unchanged = [x for x in paired if x["pct_point_gain"] == 0]
    scale_warnings_count = sum(1 for x in items if x["scale_warning"])

    avg_change = round(float(np.mean([x["pct_point_gain"] for x in paired])), 1) if paired else None
    avg_baseline = round(float(np.mean([x["baseline_pct"] for x in paired])), 1) if paired else None
    avg_followup = round(float(np.mean([x["followup_pct"] for x in paired])), 1) if paired else None

    def aggregate_by(keys: tuple[str, ...], labels: tuple[str, ...]) -> list[dict[str, Any]]:
        buckets: dict[tuple[str, ...], list[dict[str, Any]]] = {}
        for x in items:
            k = tuple(str(x.get(c) or "Unspecified") for c in keys)
            buckets.setdefault(k, []).append(x)
        out = []
        for k, group in buckets.items():
            grp_paired = [g for g in group if g["has_pair"]]
            b_avg = round(float(np.mean([g["baseline_pct"] for g in grp_paired])), 1) if grp_paired else None
            f_avg = round(float(np.mean([g["followup_pct"] for g in grp_paired])), 1) if grp_paired else None
            chg = round(f_avg - b_avg, 1) if (b_avg is not None and f_avg is not None) else None
            if chg is None:
                status = "Awaiting Follow-up"
            elif chg >= 5.0:
                status = "Showing Improvement"
            elif chg <= -2.0:
                status = "Needs Support"
            else:
                status = "Little Change"
            rec: dict[str, Any] = {lbl: val for lbl, val in zip(labels, k)}
            rec.update(
                {
                    "total_interventions": len(group),
                    "with_followup": sum(1 for g in group if g["has_followup"]),
                    "paired_count": len(grp_paired),
                    "avg_baseline": b_avg,
                    "avg_followup": f_avg,
                    "avg_change_pts": chg,
                    "status": status,
                }
            )
            out.append(rec)
        out.sort(key=lambda r: (r["avg_change_pts"] is None, -(r["avg_change_pts"] or -999)))
        return out

    by_class = aggregate_by(("grade", "school_id"), ("grade", "school_id"))
    by_subject = aggregate_by(("subject",), ("subject",))
    by_competency = aggregate_by(("subject", "topic"), ("subject", "topic"))

    improved_competencies = [c for c in by_competency if c["avg_change_pts"] is not None and c["avg_change_pts"] > 0]
    remaining_gap_competencies = [
        c for c in by_competency
        if c["avg_change_pts"] is None or c["avg_change_pts"] <= 0 or (c["avg_followup"] is not None and c["avg_followup"] < 50.0)
    ]

    # Grade × Competency progress heatmap (average observed Δ pts)
    grades = sorted({str(x.get("grade") or "Unspecified") for x in items})
    topics = sorted({str(x.get("topic") or "General") for x in items})[:10]
    heatmap_rows = []
    for g in grades:
        row_vals: dict[str, float | None] = {}
        for t in topics:
            matches = [
                x["pct_point_gain"]
                for x in paired
                if str(x.get("grade") or "Unspecified") == g and str(x.get("topic") or "General") == t
            ]
            row_vals[t] = round(float(np.mean(matches)), 1) if matches else None
        heatmap_rows.append({"grade": g, "values": row_vals})

    # Chronological improvement trend by follow-up date
    dated_paired = [x for x in paired if x.get("followup_date")]
    trend_buckets: dict[str, list[dict[str, Any]]] = {}
    for x in dated_paired:
        d = str(x["followup_date"])[:10]
        trend_buckets.setdefault(d, []).append(x)
    trend_series = [
        {
            "label": d,
            "baseline_avg": round(float(np.mean([g["baseline_pct"] for g in grp])), 1),
            "followup_avg": round(float(np.mean([g["followup_pct"] for g in grp])), 1),
            "avg_gain": round(float(np.mean([g["pct_point_gain"] for g in grp])), 1),
            "count": len(grp),
        }
        for d, grp in sorted(trend_buckets.items())
    ]

    return {
        "dataset": {
            "id": dataset["id"],
            "name": dataset["name"],
            "source_type": dataset["source_type"],
        },
        "causal_disclaimer": (
            "Before-and-after differences represent observed score changes only — they do not prove "
            "that an intervention alone caused the improvement without a controlled evaluation design."
        ),
        "summary": {
            "total_interventions": len(items),
            "completed_count": len(completed),
            "with_followup_count": len(with_followup),
            "missing_followup_count": len(missing_followup),
            "paired_count": len(paired),
            "avg_baseline_pct": avg_baseline,
            "avg_followup_pct": avg_followup,
            "avg_observed_change_pts": avg_change,
            "improved_count": len(improved),
            "declined_count": len(declined),
            "unchanged_count": len(unchanged),
            "improved_pct": round((len(improved) / len(paired)) * 100.0, 1) if paired else None,
            "scale_warnings_count": scale_warnings_count,
        },
        "interventions": items,
        "by_class": by_class,
        "by_subject": by_subject,
        "by_competency": by_competency,
        "improved_competencies": improved_competencies,
        "remaining_gap_competencies": remaining_gap_competencies,
        "progress_heatmap": {"grades": grades, "topics": topics, "rows": heatmap_rows},
        "trend_series": trend_series,
    }


def generate_followup_template_csv(conn: sqlite3.Connection, dataset_id: int, user: dict[str, Any]) -> str:
    """Downloadable CSV pre-populated with interventions awaiting follow-up scores."""
    sql = "SELECT id, target_label, subject, topic, baseline_score, status FROM interventions WHERE dataset_id = ?"
    params: list[Any] = [dataset_id]
    if user["role"] == "teacher" and user.get("school_ids"):
        ph = ",".join("?" for _ in user["school_ids"])
        sql += f" AND (school_id IN ({ph}) OR LOWER(assigned_email) = LOWER(?))"
        params.extend(user["school_ids"])
        params.append(user["email"])
    sql += " ORDER BY id ASC"
    rows = conn.execute(sql, params).fetchall()

    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["intervention_id", "target_label", "subject", "topic", "baseline_score_pct", "followup_marks", "followup_max_marks", "followup_score_pct", "followup_date", "followup_assessment_name", "notes"])
    for r in rows:
        w.writerow([r["id"], r["target_label"], r["subject"] or "", r["topic"] or "", r["baseline_score"] if r["baseline_score"] is not None else "", "", "", "", "", "Post-Intervention Check", ""])
    return out.getvalue()


def import_followup_assessments(
    conn: sqlite3.Connection,
    dataset_id: int,
    file_bytes: bytes,
    filename: str,
    user: dict[str, Any],
) -> dict[str, Any]:
    """Import follow-up assessment results from CSV/XLSX and link to existing interventions."""
    df = parse_tabular_file(file_bytes, filename)
    if df.empty:
        raise ValueError("Uploaded follow-up file contains no rows.")

    cols_map = {str(c).strip().lower(): str(c) for c in df.columns}
    def get_col(*names: str) -> str | None:
        for n in names:
            if n in cols_map:
                return cols_map[n]
        return None

    id_col = get_col("intervention_id", "id")
    target_col = get_col("target_label", "student_id", "target", "class")
    subj_col = get_col("subject")
    f_marks_col = get_col("followup_marks", "marks_obtained", "marks")
    f_max_col = get_col("followup_max_marks", "max_marks", "out_of", "total_marks")
    f_pct_col = get_col("followup_score_pct", "followup_score", "score_pct", "percentage")
    f_date_col = get_col("followup_date", "date", "assessment_date")
    f_name_col = get_col("followup_assessment_name", "assessment_name")
    notes_col = get_col("notes", "remarks")

    if not (f_pct_col or f_marks_col):
        raise ValueError("File must contain either 'followup_score_pct' (percentage) or 'followup_marks' (with optional 'followup_max_marks').")

    updated = 0
    skipped = 0
    errors: list[str] = []
    now = utc_now()

    for idx, row in df.iterrows():
        row_num = int(idx) + 2
        # Locate target intervention
        target_row = None
        if id_col:
            raw_id = _safe_float(row[id_col])
            if raw_id is not None:
                target_row = conn.execute(
                    "SELECT * FROM interventions WHERE id = ? AND dataset_id = ?",
                    (int(raw_id), dataset_id),
                ).fetchone()
        if target_row is None and target_col:
            t_val = str(row[target_col]).strip()
            s_val = str(row[subj_col]).strip() if subj_col and pd.notna(row[subj_col]) else None
            if t_val and t_val.lower() not in ("nan", "none"):
                if s_val:
                    target_row = conn.execute(
                        "SELECT * FROM interventions WHERE dataset_id = ? AND (target_label = ? OR student_id = ?) AND subject = ? ORDER BY id DESC LIMIT 1",
                        (dataset_id, t_val, t_val, s_val),
                    ).fetchone()
                else:
                    target_row = conn.execute(
                        "SELECT * FROM interventions WHERE dataset_id = ? AND (target_label = ? OR student_id = ?) ORDER BY id DESC LIMIT 1",
                        (dataset_id, t_val, t_val),
                    ).fetchone()

        if target_row is None:
            skipped += 1
            errors.append(f"Row {row_num}: No matching intervention found.")
            continue

        # Enforce teacher scope
        if user["role"] == "teacher" and user.get("school_ids"):
            if (target_row["school_id"] and target_row["school_id"] not in user["school_ids"]) and (
                (target_row["assigned_email"] or "").lower() != user["email"].lower()
            ):
                skipped += 1
                errors.append(f"Row {row_num}: Intervention #{target_row['id']} is outside your assigned schools.")
                continue

        f_marks = _safe_float(row[f_marks_col]) if f_marks_col else None
        f_max = _safe_float(row[f_max_col]) if f_max_col else None
        f_pct = _safe_float(row[f_pct_col]) if f_pct_col else None

        if f_marks is not None and f_max is not None:
            if f_max <= 0 or f_marks < 0 or f_marks > f_max:
                skipped += 1
                errors.append(f"Row {row_num}: Invalid follow-up marks ({f_marks}/{f_max}).")
                continue
            f_pct = round((f_marks / f_max) * 100.0, 1)
        elif f_marks is not None and f_pct is None:
            f_max = 100.0
            if f_marks < 0 or f_marks > 100:
                skipped += 1
                errors.append(f"Row {row_num}: Marks ({f_marks}) exceed 100 without followup_max_marks.")
                continue
            f_pct = round(f_marks, 1)
        elif f_pct is not None and (f_pct < 0 or f_pct > 100):
            skipped += 1
            errors.append(f"Row {row_num}: Percentage ({f_pct}%) must be between 0 and 100.")
            continue

        if f_pct is None:
            skipped += 1
            errors.append(f"Row {row_num}: Missing follow-up score.")
            continue

        f_date = None
        if f_date_col and pd.notna(row[f_date_col]):
            raw_d = str(row[f_date_col]).strip()
            if raw_d and raw_d.lower() != "nan":
                try:
                    f_date = pd.to_datetime(raw_d, format="mixed").strftime("%Y-%m-%d")
                except Exception:
                    f_date = None

        f_name = str(row[f_name_col]).strip() if (f_name_col and pd.notna(row[f_name_col])) else target_row["followup_assessment_name"]
        notes = str(row[notes_col]).strip() if (notes_col and pd.notna(row[notes_col]) and str(row[notes_col]).strip()) else target_row["notes"]

        conn.execute(
            """
            UPDATE interventions
            SET followup_score = ?, followup_marks = ?, followup_max_marks = ?,
                followup_date = COALESCE(?, followup_date),
                followup_assessment_name = COALESCE(?, followup_assessment_name),
                notes = ?, status = 'completed', updated_at = ?
            WHERE id = ?
            """,
            (f_pct, f_marks, f_max, f_date, f_name, notes, now, target_row["id"]),
        )
        updated += 1

    return {
        "updated": updated,
        "skipped": skipped,
        "errors": errors[:15],
        "message": f"Updated {updated} intervention(s) with follow-up assessment results ({skipped} skipped).",
    }
