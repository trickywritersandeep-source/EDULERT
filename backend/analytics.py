"""Analytics, validation, early-warning prediction, and simulation engine for EDULERT."""

from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
from typing import Any

import numpy as np
import pandas as pd

from .database import utc_now

# ---------------------------------------------------------------------------
# Flexible Column Mapping Definitions
# ---------------------------------------------------------------------------

CANONICAL_FIELDS: list[dict[str, Any]] = [
    {"key": "marks_obtained", "label": "Marks Obtained", "required": True, "description": "Numeric score earned by the learner or group."},
    {"key": "max_marks", "label": "Maximum Marks", "required": False, "description": "Total possible marks. Defaults to 100 if omitted (with a warning)."},
    {"key": "student_id", "label": "Student ID (Anonymised)", "required": False, "description": "Optional unique learner code. If absent, analysis switches to group/class level."},
    {"key": "grade", "label": "Grade / Class", "required": False, "description": "e.g., Grade 7, Class 8A, Year 9."},
    {"key": "school_id", "label": "School ID", "required": False, "description": "School code or name."},
    {"key": "school_name", "label": "School Name", "required": False, "description": "Optional friendly school name."},
    {"key": "region", "label": "Region / District / Block", "required": False, "description": "Geographic area for regional comparisons."},
    {"key": "subject", "label": "Subject", "required": False, "description": "e.g., Mathematics, Science, English, Social Studies."},
    {"key": "topic", "label": "Topic / Competency", "required": False, "description": "Specific chapter, skill, or learning outcome."},
    {"key": "assessment_name", "label": "Assessment Name", "required": False, "description": "e.g., Term 1 Exam, Diagnostic Quiz."},
    {"key": "assessment_date", "label": "Assessment Date", "required": False, "description": "Date of assessment (enables chronological trend forecasts)."},
    {"key": "gender", "label": "Gender", "required": False, "description": "Optional demographic field for equity insights only when present."},
]

SYNONYMS: dict[str, list[str]] = {
    "student_id": ["student_id", "studentid", "student", "learner_id", "learner", "roll_no", "roll", "pupil_id", "id", "anon_id", "anonymised_id", "child_id"],
    "grade": ["grade", "class", "standard", "std", "year_group", "level", "grade_level", "class_name", "section"],
    "school_id": ["school_id", "schoolid", "school_code", "sch_id", "udise", "campus_id", "school"],
    "school_name": ["school_name", "schoolname", "institution", "campus_name"],
    "region": ["region", "district", "block", "zone", "area", "cluster", "state", "city", "territory"],
    "subject": ["subject", "course", "discipline", "paper", "subject_name", "domain"],
    "topic": ["topic", "competency", "chapter", "unit", "skill", "subtopic", "outcome", "learning_outcome", "strand"],
    "assessment_name": ["assessment_name", "assessment", "exam", "test", "quiz", "term", "exam_name", "test_name", "evaluation"],
    "assessment_date": ["assessment_date", "date", "exam_date", "test_date", "timestamp", "recorded_on", "period_date"],
    "marks_obtained": ["marks_obtained", "marks", "score", "obtained", "points", "result", "achieved", "obtained_marks", "raw_score", "student_score", "mark"],
    "max_marks": ["max_marks", "maximum_marks", "total_marks", "out_of", "max_score", "full_marks", "possible_marks", "max", "total"],
    "gender": ["gender", "sex"],
}

ACTIVITY_BANK: dict[str, dict[str, list[str]]] = {
    "Mathematics": {
        "Fractions & Decimals": [
            "Visual fraction-strip & number-line matching warm-up (15 mins)",
            "Real-world recipe/measurement conversion mini-lab",
            "Scaffolded 3-tier practice sheet (visual -> guided -> independent)",
        ],
        "Linear Equations": [
            "Balance-scale visual modeling for two-step equations",
            "Error-analysis card sort: spot and fix common sign mistakes",
            "Pair-share equation solving with step-by-step check prompts",
        ],
        "Geometry & Angles": [
            "Hands-on protractor & angle-sum folding activity",
            "Color-coded diagram labeling before formula substitution",
            "Spatial reasoning exit tickets with instant feedback",
        ],
        "Data Interpretation": [
            "Student-created bar & line charts from classroom survey data",
            "Read-the-graph scavenger hunt focusing on axis scales and units",
            "Structured claim-evidence-reasoning prompts using real tables",
        ],
    },
    "Science": {
        "Force & Motion": [
            "Hands-on ramp & toy-car demonstration linking graphs to motion",
            "Annotated free-body diagram checklist for word problems",
            "Concept-check mini-quizzes comparing mass, speed, and force",
        ],
        "Chemical Reactions": [
            "Color-coded atom-counting cards for balancing equations",
            "Predict-Observe-Explain video or safe classroom demonstration",
            "Misconception reset sorting physical vs chemical changes",
        ],
        "Cell Biology": [
            "Labeled analogy poster connecting cell parts to everyday systems",
            "Quick-sketch retrieval practice with peer verification",
            "Interactive diagram drag-and-match review station",
        ],
        "Electricity & Circuits": [
            "Series vs parallel tracing activity using color-coded paths",
            "Troubleshooting broken-circuit scenario cards",
            "Step-by-step formula triangle practice for V, I, and R",
        ],
    },
    "English": {
        "Reading Comprehension": [
            "Chunked reading with margin-note questioning stems",
            "Main-idea vs supporting-detail graphic organizer",
            "Guided partner summarizing (Somebody-Wanted-But-So-Then)",
        ],
        "Grammar & Syntax": [
            "Sentence-repair detective warm-ups using anonymous samples",
            "Color-coded clause & subject-verb agreement highlighting",
            "Short contextual rewriting drills instead of isolated rules",
        ],
        "Essay Structure": [
            "Paragraph blueprint template (Claim -> Evidence -> Explanation)",
            "Exemplar comparison: annotate a strong vs developing paragraph",
            "Peer checklist revision focused on transitions and clarity",
        ],
        "Vocabulary Usage": [
            "Frayer model word maps (definition, example, non-example, visual)",
            "Context-clue detective reading cards",
            "Spaced 5-minute retrieval games with high-utility words",
        ],
    },
    "Social Studies": {
        "Civic Institutions": [
            "Flowchart mapping roles and checks across local/national bodies",
            "Real-life scenario role-play connecting rules to community outcomes",
            "T-chart comparison of citizen rights and responsibilities",
        ],
        "Historical Analysis": [
            "Timeline sequencing strips with cause-and-effect arrows",
            "Primary-source observation chart (See / Think / Wonder)",
            "Short structured debate using 2 historical perspectives",
        ],
        "Maps & Geography": [
            "Layered map reading station (scale, legend, elevation, climate)",
            "Guided atlas relay identifying regions and landforms",
            "Spatial connection journal linking terrain to human settlement",
        ],
        "Economic Basics": [
            "Classroom mini-market simulation for supply, demand, and trade",
            "Household budget scenario cards introducing opportunity cost",
            "Visual flow diagram tracking producers, goods, and consumers",
        ],
    },
    "Computer Science": {
        "Algorithms & Loops": [
            "Paper-first flowchart tracing before typing any code",
            "Unplugged human-robot loop instructions activity",
            "Parsons problems: reorder shuffled steps into a working loop",
        ],
        "Logical Reasoning": [
            "Truth-table puzzle warm-ups with everyday IF/THEN statements",
            "Step-by-step debugging checklist for spotting logic flaws",
            "Small-group branching-story design activity",
        ],
        "Digital Citizenship": [
            "Case-study discussion cards on privacy and online credibility",
            "Source-verification checklist workshop using sample articles",
            "Scenario-based digital footprint reflection prompt",
        ],
        "Spreadsheets & Data": [
            "Guided formula builder clinic (SUM, AVERAGE, COUNT, IF)",
            "Error-spotting lab fixing broken cell references",
            "Mini data-storytelling task turning a table into a clean chart",
        ],
    },
}

DEFAULT_ACTIVITIES = [
    "Run a 15-minute diagnostic warm-up to pinpoint the exact misconception step",
    "Provide a worked example paired with a faded scaffold practice sheet",
    "Group learners by specific skill gap for targeted 20-minute small-group coaching",
    "Schedule a low-stakes follow-up mastery check within 7–10 days",
]

FACULTY_MODULE_BANK: dict[str, str] = {
    "Mathematics": "Conceptual & Visual Mathematics Pedagogy Workshop (Error Analysis + Scaffolded Modeling)",
    "Science": "Inquiry-Led Science Teaching & Misconception Reset Lab",
    "English": "Structured Literacy & Evidence-Based Writing Coaching Clinic",
    "Social Studies": "Source-Based Reasoning & Active Discussion Facilitation Workshop",
    "Computer Science": "Unplugged Computational Thinking & Debugging Pedagogy Session",
}


def _norm_col(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def parse_tabular_file(file_bytes: bytes, filename: str) -> pd.DataFrame:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    buf = io.BytesIO(file_bytes)
    if ext in ("csv", "txt"):
        if b"\x00" in file_bytes[:4096]:
            raise ValueError("This file appears to be binary rather than a plain-text CSV. Please upload a valid UTF-8 CSV or .xlsx file.")
        # Handle UTF-8 BOM or latin-1 fallback
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                buf.seek(0)
                return pd.read_csv(buf, encoding=enc)
            except UnicodeDecodeError:
                continue
        raise ValueError("Unable to decode CSV file encoding. Please save it as UTF-8 CSV.")
    elif ext in ("xlsx", "xlsm"):
        if not file_bytes.startswith(b"PK\x03\x04"):
            raise ValueError("Invalid Excel file signature. Please upload a genuine .xlsx workbook.")
        try:
            return pd.read_excel(buf, engine="openpyxl")
        except Exception as exc:
            raise ValueError(f"Unable to read Excel file: {exc}") from exc
    elif ext == "xls":
        raise ValueError("Legacy binary .xls files are not supported. Please save the spreadsheet as .xlsx or .csv and upload again.")
    else:
        raise ValueError("Unsupported file format. Please upload a .csv or .xlsx file.")


def auto_detect_mapping(columns: list[str]) -> dict[str, str]:
    """Match uploaded column headers to canonical EDULERT fields."""
    norm_map = {col: _norm_col(col) for col in columns}
    mapping: dict[str, str] = {}
    used_cols: set[str] = set()

    # Exact synonym match first
    for field in CANONICAL_FIELDS:
        key = field["key"]
        syns = SYNONYMS.get(key, [key])
        for syn in syns:
            for orig, norm in norm_map.items():
                if orig in used_cols:
                    continue
                if norm == syn:
                    mapping[key] = orig
                    used_cols.add(orig)
                    break
            if key in mapping:
                break

    # Partial substring match for remaining fields
    for field in CANONICAL_FIELDS:
        key = field["key"]
        if key in mapping:
            continue
        syns = SYNONYMS.get(key, [key])
        for syn in syns:
            if len(syn) < 4:
                continue
            for orig, norm in norm_map.items():
                if orig in used_cols:
                    continue
                if syn in norm:
                    mapping[key] = orig
                    used_cols.add(orig)
                    break
            if key in mapping:
                break

    return mapping


def _derive_academic_year(date_str: str | None) -> str | None:
    if not date_str:
        return None
    try:
        dt = pd.to_datetime(date_str)
        y = dt.year
        if dt.month >= 6:
            return f"{y}-{str(y + 1)[-2:]}"
        return f"{y - 1}-{str(y)[-2:]}"
    except Exception:
        return None


def _clean_text(val: Any) -> str | None:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    s = str(val).strip()
    if s == "" or s.lower() in ("nan", "none", "null", "n/a", "-"):
        return None
    return s


def validate_dataframe(
    df: pd.DataFrame,
    mapping: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Validate uploaded DataFrame and compute detailed data quality report."""
    columns = [str(c) for c in df.columns]
    df_clean = df.copy()
    df_clean.columns = columns

    detected = auto_detect_mapping(columns) if mapping is None else dict(mapping)
    # Remove mappings referencing nonexistent columns
    detected = {k: v for k, v in detected.items() if v in columns}

    total_rows = int(len(df_clean))
    warnings: list[str] = []
    missing_summary: dict[str, dict[str, Any]] = {}

    # Column header hygiene checks
    unnamed_cols = [c for c in columns if c.strip() == "" or c.lower().startswith("unnamed:")]
    if unnamed_cols:
        warnings.append(f"Found {len(unnamed_cols)} blank or unnamed column header(s): {', '.join(unnamed_cols[:5])}.")
    lower_seen: dict[str, int] = {}
    for c in columns:
        k = c.strip().lower()
        lower_seen[k] = lower_seen.get(k, 0) + 1
    dup_headers = [k for k, cnt in lower_seen.items() if cnt > 1 and k]
    if dup_headers:
        warnings.append(f"Duplicate or case-colliding column names detected: {', '.join(dup_headers)}.")

    # Infer simple column data types for transparency
    column_types: dict[str, str] = {}
    for col in columns:
        true_miss = int(df_clean[col].apply(lambda x: _clean_text(x) is None).sum())
        pct = round((true_miss / total_rows) * 100.0, 1) if total_rows else 0.0
        missing_summary[col] = {"missing_count": true_miss, "missing_pct": pct}
        if true_miss > 0:
            warnings.append(f"Column '{col}' has {true_miss} missing value(s) ({pct}%).")
        non_null = df_clean[col].dropna()
        if len(non_null) == 0:
            column_types[col] = "empty"
        else:
            num_ok = float(pd.to_numeric(non_null, errors="coerce").notna().mean())
            if num_ok >= 0.95:
                column_types[col] = "numeric"
            elif num_ok >= 0.5:
                column_types[col] = "mixed (numeric)"
            else:
                dt_ok = float(pd.to_datetime(non_null.astype(str), errors="coerce", format="mixed").notna().mean())
                if dt_ok >= 0.95:
                    column_types[col] = "date"
                elif dt_ok >= 0.5:
                    column_types[col] = "mixed (date)"
                else:
                    column_types[col] = "text"

    duplicate_rows = int(df_clean.duplicated().sum()) if total_rows else 0
    if duplicate_rows > 0:
        warnings.append(f"Detected {duplicate_rows} exact duplicate row(s). You can remove duplicates before importing.")

    # Logical key duplicate check (e.g., same student/subject/topic/assessment entered twice)
    key_candidates = [detected[k] for k in ("student_id", "school_id", "grade", "subject", "topic", "assessment_name", "assessment_date") if k in detected]
    key_duplicate_rows = 0
    if len(key_candidates) >= 3 and total_rows > 0:
        key_duplicate_rows = int(df_clean.duplicated(subset=key_candidates).sum())
        if key_duplicate_rows > duplicate_rows:
            extra_dups = key_duplicate_rows - duplicate_rows
            warnings.append(
                f"Detected {extra_dups} additional potential duplicate assessment key(s) sharing ({', '.join(key_candidates[:5])}) with differing values — please verify."
            )

    # Check marks validity
    invalid_marks = 0
    out_of_range = 0
    missing_max = 0
    invalid_dates = 0

    marks_col = detected.get("marks_obtained")
    max_col = detected.get("max_marks")
    date_col = detected.get("assessment_date")

    if not marks_col:
        warnings.append("Required field 'Marks Obtained' is not mapped. Please select the score column before importing.")
    else:
        marks_num = pd.to_numeric(df_clean[marks_col], errors="coerce")
        invalid_marks = int(marks_num.isna().sum())
        if invalid_marks > 0:
            warnings.append(f"{invalid_marks} row(s) have missing or non-numeric marks in '{marks_col}'.")
        neg_marks = int((marks_num < 0).sum())
        if neg_marks > 0:
            warnings.append(f"{neg_marks} row(s) have negative marks in '{marks_col}'.")
            out_of_range += neg_marks

        if max_col:
            max_num = pd.to_numeric(df_clean[max_col], errors="coerce")
            bad_max = int((max_num.isna() | (max_num <= 0)).sum())
            missing_max = bad_max
            if bad_max > 0:
                warnings.append(f"{bad_max} row(s) have missing, zero, or invalid maximum marks in '{max_col}'.")
            over_max = int(((marks_num.notna()) & (max_num.notna()) & (max_num > 0) & (marks_num > max_num)).sum())
            if over_max > 0:
                warnings.append(f"{over_max} row(s) have marks obtained greater than maximum marks.")
                out_of_range += over_max
        else:
            warnings.append("No 'Maximum Marks' column mapped. EDULERT will assume scores are out of 100.")
            over_100 = int((marks_num > 100).sum())
            if over_100 > 0:
                warnings.append(f"{over_100} row(s) exceed 100 without a mapped Maximum Marks column — verify scale.")
                out_of_range += over_100

    if date_col:
        parsed_dates = pd.to_datetime(df_clean[date_col], errors="coerce", format="mixed")
        non_empty = df_clean[date_col].apply(lambda x: _clean_text(x) is not None)
        invalid_dates = int((non_empty & parsed_dates.isna()).sum())
        if invalid_dates > 0:
            warnings.append(f"{invalid_dates} row(s) contain unparseable dates in '{date_col}'.")

    # Note optional missing fields clearly without inventing data
    optional_absent = []
    for field_key, label in [
        ("student_id", "Student ID"),
        ("subject", "Subject"),
        ("topic", "Topic / Competency"),
        ("grade", "Grade / Class"),
        ("school_id", "School ID"),
        ("region", "Region / District"),
        ("assessment_date", "Assessment Date"),
        ("gender", "Gender"),
    ]:
        if field_key not in detected:
            optional_absent.append(label)
    if optional_absent:
        warnings.append(
            f"Optional fields not present: {', '.join(optional_absent)}. EDULERT adapts automatically and never fabricates missing fields or attendance."
        )

    # Calculate quality score (0–100)
    penalty = 0.0
    if total_rows > 0:
        if not marks_col:
            penalty += 40.0
        penalty += min(25.0, (duplicate_rows / total_rows) * 100.0 * 0.8)
        penalty += min(25.0, (invalid_marks / total_rows) * 100.0 * 1.1)
        penalty += min(15.0, (out_of_range / total_rows) * 100.0 * 0.9)
        penalty += min(10.0, (missing_max / total_rows) * 100.0 * 0.6)
        penalty += min(8.0, (invalid_dates / total_rows) * 100.0 * 0.4)
        # Mild penalty for sparse columns in mapped fields
        mapped_miss_pcts = [missing_summary[c]["missing_pct"] for c in detected.values() if c in missing_summary]
        if mapped_miss_pcts:
            penalty += min(10.0, (sum(mapped_miss_pcts) / len(mapped_miss_pcts)) * 0.2)

    quality_score = round(max(0.0, min(100.0, 100.0 - penalty)), 1)

    # Preview rows (first 25, JSON safe)
    preview_df = df_clean.head(25).copy()
    preview_rows: list[dict[str, Any]] = []
    for _, row in preview_df.iterrows():
        preview_rows.append(
            {col: ("" if _clean_text(row[col]) is None else str(row[col])) for col in columns}
        )

    valid_importable_rows = 0
    if marks_col:
        marks_num = pd.to_numeric(df_clean[marks_col], errors="coerce")
        valid_mask = marks_num.notna() & (marks_num >= 0)
        if max_col:
            max_num = pd.to_numeric(df_clean[max_col], errors="coerce")
            valid_mask = valid_mask & max_num.notna() & (max_num > 0) & (marks_num <= max_num)
        else:
            valid_mask = valid_mask & (marks_num <= 100)
        valid_importable_rows = int(valid_mask.sum())

    return {
        "columns": columns,
        "column_types": column_types,
        "canonical_fields": CANONICAL_FIELDS,
        "suggested_mapping": detected,
        "total_rows": total_rows,
        "duplicate_rows": duplicate_rows,
        "key_duplicate_rows": key_duplicate_rows,
        "invalid_marks": invalid_marks,
        "out_of_range_rows": out_of_range,
        "missing_max_rows": missing_max,
        "invalid_dates": invalid_dates,
        "valid_rows": valid_importable_rows,
        "quality_score": quality_score,
        "missing_summary": missing_summary,
        "warnings": warnings,
        "preview_rows": preview_rows,
        "can_import": bool(marks_col) and valid_importable_rows > 0,
    }


def ingest_dataframe(
    conn: sqlite3.Connection,
    df: pd.DataFrame,
    mapping: dict[str, str],
    dataset_name: str,
    file_name: str,
    uploaded_by: str,
    description: str = "",
    drop_duplicates: bool = True,
    skip_invalid_rows: bool = True,
    activate: bool = True,
) -> dict[str, Any]:
    """Normalize, validate, and commit uploaded dataset to SQLite."""
    columns = [str(c) for c in df.columns]
    df_work = df.copy()
    df_work.columns = columns

    report = validate_dataframe(df_work, mapping)
    if not report["can_import"]:
        raise ValueError("Dataset cannot be imported: ensure 'Marks Obtained' is mapped to a column containing numeric scores.")

    clean_map = {k: v for k, v in mapping.items() if v in columns}
    marks_col = clean_map["marks_obtained"]
    max_col = clean_map.get("max_marks")

    if drop_duplicates:
        df_work = df_work.drop_duplicates()

    records_to_insert: list[tuple[Any, ...]] = []
    skipped = 0
    seen_flags = {
        "has_student_id": False,
        "has_grade": False,
        "has_school_id": False,
        "has_region": False,
        "has_subject": False,
        "has_topic": False,
        "has_assessment_name": False,
        "has_date": False,
        "has_gender": False,
        "has_attendance": False,
    }

    for _, row in df_work.iterrows():
        raw_marks = row[marks_col]
        try:
            marks_val = float(raw_marks)
            if np.isnan(marks_val):
                raise ValueError("nan")
        except Exception:
            skipped += 1
            continue

        if max_col:
            try:
                max_val = float(row[max_col])
                if np.isnan(max_val) or max_val <= 0:
                    raise ValueError("bad max")
            except Exception:
                if skip_invalid_rows:
                    skipped += 1
                    continue
                max_val = 100.0
        else:
            max_val = 100.0

        if skip_invalid_rows and (marks_val < 0 or marks_val > max_val):
            skipped += 1
            continue

        pct = round(max(0.0, min(100.0, (marks_val / max_val) * 100.0)), 1)

        def get_field(key: str) -> str | None:
            col = clean_map.get(key)
            return _clean_text(row[col]) if col else None

        student_id = get_field("student_id")
        grade = get_field("grade")
        school_id = get_field("school_id")
        school_name = get_field("school_name") or school_id
        region = get_field("region")
        subject = get_field("subject")
        topic = get_field("topic")
        assessment_name = get_field("assessment_name")
        raw_date = get_field("assessment_date")
        gender = get_field("gender")

        parsed_date = None
        acad_year = None
        if raw_date:
            try:
                dt = pd.to_datetime(raw_date, format="mixed")
                parsed_date = dt.strftime("%Y-%m-%d")
                acad_year = _derive_academic_year(parsed_date)
            except Exception:
                parsed_date = None

        if student_id:
            seen_flags["has_student_id"] = True
        if grade:
            seen_flags["has_grade"] = True
        if school_id:
            seen_flags["has_school_id"] = True
        if region:
            seen_flags["has_region"] = True
        if subject:
            seen_flags["has_subject"] = True
        if topic:
            seen_flags["has_topic"] = True
        if assessment_name:
            seen_flags["has_assessment_name"] = True
        if parsed_date:
            seen_flags["has_date"] = True
        if gender:
            seen_flags["has_gender"] = True

        row_hash = hashlib.md5(
            f"{student_id}|{grade}|{school_id}|{subject}|{topic}|{assessment_name}|{parsed_date}|{marks_val}|{max_val}".encode()
        ).hexdigest()

        records_to_insert.append(
            (
                None,
                student_id,
                grade,
                school_id,
                school_name,
                region,
                subject,
                topic,
                assessment_name,
                parsed_date,
                acad_year,
                round(marks_val, 2),
                round(max_val, 2),
                pct,
                gender,
                row_hash,
            )
        )

    if not records_to_insert:
        raise ValueError("No valid assessment records remained after validation rules were applied.")

    if activate:
        conn.execute("UPDATE datasets SET is_active = 0")

    now = utc_now()
    cursor = conn.execute(
        """
        INSERT INTO datasets (
            name, description, source_type, file_name, uploaded_by, uploaded_at,
            row_count, skipped_rows, duplicate_count, quality_score,
            warnings_json, missing_summary_json, column_mapping_json, schema_flags_json, is_active
        ) VALUES (?, ?, 'uploaded', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            dataset_name.strip() or file_name,
            description.strip() or f"Uploaded file '{file_name}' with {len(records_to_insert)} validated assessment records.",
            file_name,
            uploaded_by,
            now,
            len(records_to_insert),
            skipped,
            report["duplicate_rows"],
            report["quality_score"],
            json.dumps(report["warnings"]),
            json.dumps(report["missing_summary"]),
            json.dumps(clean_map),
            json.dumps(seen_flags),
            1 if activate else 0,
        ),
    )
    dataset_id = int(cursor.lastrowid)

    conn.executemany(
        """
        INSERT INTO assessments (
            dataset_id, student_id, grade, school_id, school_name, region,
            subject, topic, assessment_name, assessment_date, academic_year,
            marks_obtained, max_marks, percentage, gender, row_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [(dataset_id, *r[1:]) for r in records_to_insert],
    )

    from .database import serialize_dataset

    row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
    return serialize_dataset(row)


# ---------------------------------------------------------------------------
# DataFrame Loader with Role & Filter Scoping
# ---------------------------------------------------------------------------

def load_filtered_df(
    conn: sqlite3.Connection,
    dataset_id: int,
    user: dict[str, Any] | None = None,
    filters: dict[str, Any] | None = None,
    respect_teacher_scope: bool = True,
) -> pd.DataFrame:
    """Load assessments for a dataset, applying teacher scope and user filters."""
    clauses = ["dataset_id = ?"]
    params: list[Any] = [dataset_id]
    filters = filters or {}

    if respect_teacher_scope and user and user.get("role") == "teacher":
        school_ids = user.get("school_ids") or []
        grades = user.get("grades") or []
        subjects = user.get("subjects") or []
        # Apply teacher scope only when dataset actually contains those columns
        ds_row = conn.execute("SELECT schema_flags_json FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        flags = json.loads(ds_row[0] or "{}") if ds_row else {}
        if school_ids and flags.get("has_school_id"):
            ph = ",".join("?" for _ in school_ids)
            clauses.append(f"school_id IN ({ph})")
            params.extend(school_ids)
        if grades and flags.get("has_grade"):
            ph = ",".join("?" for _ in grades)
            clauses.append(f"grade IN ({ph})")
            params.extend(grades)
        if subjects and flags.get("has_subject"):
            ph = ",".join("?" for _ in subjects)
            clauses.append(f"subject IN ({ph})")
            params.extend(subjects)

    for col in ("region", "school_id", "grade", "subject", "topic", "assessment_name", "academic_year", "gender"):
        val = filters.get(col)
        if val and val != "all":
            clauses.append(f"{col} = ?")
            params.append(val)

    sql = f"SELECT * FROM assessments WHERE {' AND '.join(clauses)}"
    df = pd.read_sql_query(sql, conn, params=params)
    if not df.empty:
        df["percentage"] = pd.to_numeric(df["percentage"], errors="coerce").fillna(0.0)
        df["school_display"] = df["school_name"].fillna(df["school_id"]).fillna("Unspecified School")
        df["subject_display"] = df["subject"].fillna("Unspecified Subject")
        df["topic_display"] = df["topic"].fillna("General Assessment")
        df["grade_display"] = df["grade"].fillna("Unspecified Grade")
        df["region_display"] = df["region"].fillna("Unspecified Region")
        df["year_display"] = df["academic_year"].fillna("Undated")
        df["period_label"] = df["assessment_name"].fillna(df["assessment_date"]).fillna("Assessment")
    return df


def get_filter_options(
    conn: sqlite3.Connection,
    dataset_id: int,
    user: dict[str, Any] | None = None,
) -> dict[str, list[str]]:
    df = load_filtered_df(conn, dataset_id, user=user, respect_teacher_scope=True)
    if df.empty:
        # Fallback to unfiltered options if teacher scope yielded no rows on a newly uploaded dataset
        df = load_filtered_df(conn, dataset_id, user=None, respect_teacher_scope=False)
    def uniq(col: str) -> list[str]:
        if col not in df.columns:
            return []
        vals = sorted({str(v) for v in df[col].dropna().unique() if str(v).strip()})
        return vals

    return {
        "regions": uniq("region"),
        "schools": [
            {"school_id": sid, "school_name": str(sub["school_display"].iloc[0]), "region": str(sub["region_display"].iloc[0])}
            for sid, sub in (df.dropna(subset=["school_id"]).groupby("school_id") if "school_id" in df.columns else [])
        ],
        "grades": uniq("grade"),
        "subjects": uniq("subject"),
        "topics": uniq("topic"),
        "assessment_names": uniq("assessment_name"),
        "academic_years": uniq("academic_year"),
        "genders": uniq("gender"),
    }


def _recommended_activities(subject: str | None, topic: str | None) -> list[str]:
    if subject and subject in ACTIVITY_BANK:
        tmap = ACTIVITY_BANK[subject]
        if topic and topic in tmap:
            return tmap[topic]
        # Return first topic's activities blended with general advice
        first = next(iter(tmap.values()))
        return first[:2] + [DEFAULT_ACTIVITIES[0]]
    return DEFAULT_ACTIVITIES[:3]


def _predict_next_score(scores: list[float]) -> tuple[float, float, str, str]:
    """Damped OLS linear trend prediction returning (predicted, slope_per_step, trend_label, confidence)."""
    n = len(scores)
    if n == 0:
        return 0.0, 0.0, "Insufficient Data", "Low"
    if n == 1:
        return round(scores[0], 1), 0.0, "Single Snapshot", "Low"

    arr = np.array(scores, dtype=float)
    x = np.arange(n, dtype=float)

    # Fit simple linear slope using numpy polyfit
    slope, intercept = np.polyfit(x, arr, 1)

    # Compare recent 3 points vs earlier points for momentum signal
    recent_window = min(3, n)
    recent_mean = float(np.mean(arr[-recent_window:]))
    last_val = float(arr[-1])

    # Dampen extrapolation to avoid wild swings on noisy/short histories
    damping = 0.55 if n < 4 else (0.72 if n < 7 else 0.85)
    raw_next = intercept + slope * n
    # Blend damped regression with recent average for stability
    blended = 0.60 * raw_next + 0.40 * (recent_mean + slope * damping)
    # Keep change reasonable relative to last observed score
    max_delta = 18.0
    blended = float(np.clip(blended, last_val - max_delta, last_val + max_delta))
    predicted = round(float(np.clip(blended, 0.0, 100.0)), 1)

    if slope <= -2.0:
        trend_label = "Declining Rapidly"
    elif slope <= -0.8:
        trend_label = "Slightly Declining"
    elif slope >= 1.8:
        trend_label = "Improving Strongly"
    elif slope >= 0.7:
        trend_label = "Improving"
    else:
        trend_label = "Steady"

    # Confidence based on history length and variance
    std_val = float(np.std(arr))
    if n >= 6 and std_val < 16:
        confidence = "High"
    elif n >= 3:
        confidence = "Medium"
    else:
        confidence = "Low"

    return predicted, round(float(slope), 2), trend_label, confidence


def compute_risk_profiles(
    df: pd.DataFrame,
    schema_flags: dict[str, Any],
    proficiency_threshold: float = 50.0,
    at_risk_threshold: float = 45.0,
    limit: int | None = None,
) -> dict[str, Any]:
    """Compute explainable early-warning risk profiles for students (or groups if student_id missing)."""
    if df.empty:
        return {
            "entity_mode": "student" if schema_flags.get("has_student_id") else "group",
            "profiles": [],
            "counts": {"high_risk": 0, "watchlist": 0, "on_track": 0, "total": 0},
        }

    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    entity_mode = "student" if has_student_id else "group"

    # Compute peer baselines per grade (for overall average comparison) and per (grade, subject)
    grade_baselines = df.groupby("grade_display")["percentage"].mean().to_dict()
    peer_baselines = df.groupby(["grade_display", "subject_display"])["percentage"].mean().to_dict()
    global_mean = float(df["percentage"].mean())

    # Sort chronologically if date is available
    sort_cols = [c for c in ("assessment_date", "assessment_name", "id") if c in df.columns]
    df_sorted = df.sort_values(sort_cols, na_position="last") if sort_cols else df

    if entity_mode == "student":
        grouped = df_sorted.groupby("student_id", dropna=True)
    else:
        grouped = df_sorted.groupby(["school_display", "grade_display", "subject_display"], dropna=False)

    profiles: list[dict[str, Any]] = []

    for key, sub in grouped:
        if entity_mode == "student":
            entity_id = str(key)
            label = entity_id
            grade = str(sub["grade_display"].iloc[-1])
            school_id = str(sub["school_id"].iloc[-1]) if sub["school_id"].notna().any() else None
            school_name = str(sub["school_display"].iloc[-1])
            region = str(sub["region_display"].iloc[-1])
            gender = str(sub["gender"].iloc[-1]) if sub["gender"].notna().any() else None
        else:
            school_name, grade, subj_key = key
            entity_id = f"{school_name} | {grade} | {subj_key}"
            label = f"{grade} — {subj_key} ({school_name})"
            school_id = str(sub["school_id"].iloc[-1]) if sub["school_id"].notna().any() else None
            region = str(sub["region_display"].iloc[-1])
            gender = None

        # Aggregate chronological sequence (average per assessment period so multi-subject students have clean timeline)
        if schema_flags.get("has_date") and sub["assessment_date"].notna().any():
            timeline_df = (
                sub.groupby(["assessment_date", "period_label"], dropna=False)["percentage"]
                .mean()
                .reset_index()
                .sort_values("assessment_date")
            )
            scores_seq = [float(x) for x in timeline_df["percentage"].tolist()]
        else:
            scores_seq = [float(x) for x in sub["percentage"].tolist()]

        current_avg = round(float(sub["percentage"].mean()), 1)
        recent_avg = round(float(np.mean(scores_seq[-min(3, len(scores_seq)):])), 1)
        predicted_next, slope, trend_label, confidence = _predict_next_score(scores_seq)

        # Subject & topic breakdown to locate exact weakest area
        subj_means = sub.groupby("subject_display")["percentage"].mean().sort_values()
        weakest_subject = str(subj_means.index[0]) if len(subj_means) else "General"
        weakest_subject_score = round(float(subj_means.iloc[0]), 1) if len(subj_means) else current_avg

        topic_means = sub.groupby(["subject_display", "topic_display"])["percentage"].agg(["mean", "count"]).reset_index()
        topic_means = topic_means.sort_values("mean")
        weakest_topic = str(topic_means["topic_display"].iloc[0]) if len(topic_means) else "General Assessment"
        weakest_topic_subj = str(topic_means["subject_display"].iloc[0]) if len(topic_means) else weakest_subject
        weakest_topic_score = round(float(topic_means["mean"].iloc[0]), 1) if len(topic_means) else current_avg

        # Peer baseline comparison (apples-to-apples: overall avg vs grade overall avg; subject avg in group mode)
        if entity_mode == "student":
            peer_avg = float(grade_baselines.get(grade, global_mean))
        else:
            peer_avg = float(peer_baselines.get((grade, weakest_subject), global_mean))
        gap_vs_peer = round(current_avg - peer_avg, 1)

        # Sudden drop detection
        sudden_drop = 0.0
        if len(scores_seq) >= 2:
            sudden_drop = round(scores_seq[-2] - scores_seq[-1], 1)

        # Overall change from early to recent
        overall_delta = 0.0
        if len(scores_seq) >= 3:
            k = max(1, len(scores_seq) // 3)
            overall_delta = round(float(np.mean(scores_seq[-k:]) - np.mean(scores_seq[:k])), 1)
        elif len(scores_seq) == 2:
            overall_delta = round(scores_seq[-1] - scores_seq[0], 1)

        below_thresh_count = int((sub["percentage"] < proficiency_threshold).sum())
        total_records = int(len(sub))
        below_ratio = below_thresh_count / total_records if total_records else 0.0

        # Transparent, interpretable Risk Score (0-100)
        score_component = max(0.0, (68.0 - recent_avg) * 1.05)  # higher if recent avg is low
        trend_component = max(0.0, -slope * 6.5)  # higher if declining
        pred_component = max(0.0, (proficiency_threshold + 5.0 - predicted_next) * 0.7)
        consistency_component = below_ratio * 22.0
        drop_component = max(0.0, (sudden_drop - 8.0) * 0.65)
        risk_score = round(float(np.clip(
            score_component + trend_component + pred_component + consistency_component + drop_component,
            0.0,
            100.0,
        )), 1)

        if risk_score >= 55 or predicted_next < at_risk_threshold or recent_avg < at_risk_threshold:
            risk_level = "High Risk"
        elif risk_score >= 30 or predicted_next < proficiency_threshold + 6 or slope <= -1.2:
            risk_level = "Watchlist"
        else:
            risk_level = "On Track"

        # Build plain-language explanations ("Why EDULERT flagged this")
        reasons: list[str] = []
        if recent_avg < at_risk_threshold:
            reasons.append(f"Recent average ({recent_avg}%) is below the early-warning mark ({at_risk_threshold:.0f}%).")
        elif recent_avg < proficiency_threshold:
            reasons.append(f"Recent average ({recent_avg}%) is below proficiency target ({proficiency_threshold:.0f}%).")
        if overall_delta <= -8.0:
            reasons.append(f"Performance declined by {abs(overall_delta):.1f} pts compared with earlier assessments.")
        elif slope <= -1.0:
            reasons.append(f"Steady downward trajectory (~{slope:.1f} pts per assessment period).")
        if sudden_drop >= 10.0:
            reasons.append(f"Sharp recent drop of {sudden_drop:.1f} pts on the latest check-in.")
        if gap_vs_peer <= -10.0:
            reasons.append(f"Scoring {abs(gap_vs_peer):.1f} pts below the {grade} peer average ({peer_avg:.1f}%).")
        if weakest_topic_score < proficiency_threshold:
            reasons.append(f"Lowest mastery in '{weakest_topic}' ({weakest_topic_subj}): {weakest_topic_score}% average.")
        if not reasons:
            if trend_label.startswith("Improving"):
                reasons.append(f"Positive momentum (+{abs(overall_delta):.1f} pts overall) with steady topic mastery.")
            else:
                reasons.append(f"Maintaining stable performance ({current_avg}% avg) above proficiency target.")

        activities = _recommended_activities(weakest_topic_subj, weakest_topic)

        profiles.append(
            {
                "entity_id": entity_id,
                "entity_mode": entity_mode,
                "label": label,
                "grade": grade,
                "school_id": school_id,
                "school_name": school_name,
                "region": region,
                "gender": gender,
                "assessment_count": total_records,
                "period_count": len(scores_seq),
                "current_avg": current_avg,
                "recent_avg": recent_avg,
                "predicted_next": predicted_next,
                "trend_slope": slope,
                "trend_label": trend_label,
                "overall_delta": overall_delta,
                "confidence": confidence,
                "peer_avg": round(peer_avg, 1),
                "gap_vs_peer": gap_vs_peer,
                "risk_score": risk_score,
                "risk_level": risk_level,
                "weakest_subject": weakest_subject,
                "weakest_subject_score": weakest_subject_score,
                "weakest_topic": weakest_topic,
                "weakest_topic_subject": weakest_topic_subj,
                "weakest_topic_score": weakest_topic_score,
                "below_threshold_count": below_thresh_count,
                "reasons": reasons[:4],
                "recommended_activities": activities,
            }
        )

    profiles.sort(key=lambda p: (-p["risk_score"], p["predicted_next"]))
    counts = {
        "high_risk": sum(1 for p in profiles if p["risk_level"] == "High Risk"),
        "watchlist": sum(1 for p in profiles if p["risk_level"] == "Watchlist"),
        "on_track": sum(1 for p in profiles if p["risk_level"] == "On Track"),
        "total": len(profiles),
    }

    if limit is not None:
        profiles = profiles[:limit]

    return {
        "entity_mode": entity_mode,
        "profiles": profiles,
        "counts": counts,
    }


def compute_student_detail(
    conn: sqlite3.Connection,
    dataset_id: int,
    entity_id: str,
    schema_flags: dict[str, Any],
    proficiency_threshold: float = 50.0,
) -> dict[str, Any] | None:
    """Detailed longitudinal history, topic breakdown, forecast, remarks, and interventions for one student/group."""
    has_student_id = bool(schema_flags.get("has_student_id"))
    if has_student_id:
        df = pd.read_sql_query(
            "SELECT * FROM assessments WHERE dataset_id = ? AND student_id = ? ORDER BY assessment_date, id",
            conn,
            params=[dataset_id, entity_id],
        )
    else:
        parts = [p.strip() for p in entity_id.split("|")]
        if len(parts) == 3:
            school_disp, grade, subj = parts
            df = pd.read_sql_query(
                """
                SELECT * FROM assessments
                WHERE dataset_id = ? AND COALESCE(school_name, school_id, 'Unspecified School') = ?
                  AND COALESCE(grade, 'Unspecified Grade') = ?
                  AND COALESCE(subject, 'Unspecified Subject') = ?
                ORDER BY assessment_date, id
                """,
                conn,
                params=[dataset_id, school_disp, grade, subj],
            )
        else:
            return None

    if df.empty:
        return None

    df["percentage"] = pd.to_numeric(df["percentage"], errors="coerce").fillna(0.0)
    df["school_display"] = df["school_name"].fillna(df["school_id"]).fillna("Unspecified School")
    df["subject_display"] = df["subject"].fillna("Unspecified Subject")
    df["topic_display"] = df["topic"].fillna("General Assessment")
    df["grade_display"] = df["grade"].fillna("Unspecified Grade")
    df["region_display"] = df["region"].fillna("Unspecified Region")
    df["year_display"] = df["academic_year"].fillna("Undated")
    df["period_label"] = df["assessment_name"].fillna(df["assessment_date"]).fillna("Assessment")

    # Compute peer comparison using same grade
    grade_val = df["grade"].iloc[-1] if df["grade"].notna().any() else None
    grade_peer_overall = None
    if grade_val:
        peer_df = pd.read_sql_query(
            "SELECT subject, percentage FROM assessments WHERE dataset_id = ? AND grade = ?",
            conn,
            params=[dataset_id, grade_val],
        )
        peer_by_subj = peer_df.groupby("subject")["percentage"].mean().to_dict() if not peer_df.empty else {}
        grade_peer_overall = round(float(peer_df["percentage"].mean()), 1) if not peer_df.empty else None
    else:
        peer_by_subj = {}

    risk_bundle = compute_risk_profiles(df, schema_flags, proficiency_threshold=proficiency_threshold)
    profile = risk_bundle["profiles"][0] if risk_bundle["profiles"] else {}
    if profile and grade_peer_overall is not None:
        profile["peer_avg"] = grade_peer_overall
        profile["gap_vs_peer"] = round(profile["current_avg"] - grade_peer_overall, 1)
        if profile["gap_vs_peer"] <= -10.0:
            peer_reason = f"Scoring {abs(profile['gap_vs_peer']):.1f} pts below the {profile['grade']} peer average ({grade_peer_overall:.1f}%)."
            if not any("peer average" in r for r in profile.get("reasons", [])):
                profile["reasons"] = ([peer_reason] + profile.get("reasons", []))[:4]

    # Timeline (average per period)
    if schema_flags.get("has_date") and df["assessment_date"].notna().any():
        tl = (
            df.groupby(["assessment_date", "period_label"], dropna=False)["percentage"]
            .mean()
            .reset_index()
            .sort_values("assessment_date")
        )
        timeline = [
            {
                "label": str(r["period_label"]),
                "date": str(r["assessment_date"]),
                "score": round(float(r["percentage"]), 1),
            }
            for _, r in tl.iterrows()
        ]
    else:
        timeline = [
            {
                "label": f"{r['period_label']} #{i + 1}",
                "date": str(r["assessment_date"] or ""),
                "score": round(float(r["percentage"]), 1),
            }
            for i, (_, r) in enumerate(df.iterrows())
        ]

    # Subject breakdown with peer avg
    subject_breakdown = []
    for subj, sub in df.groupby("subject_display"):
        s_scores = [float(x) for x in sub["percentage"].tolist()]
        pred, slope, tlabel, conf = _predict_next_score(s_scores)
        subject_breakdown.append(
            {
                "subject": str(subj),
                "avg_score": round(float(sub["percentage"].mean()), 1),
                "peer_avg": round(float(peer_by_subj.get(subj, sub["percentage"].mean())), 1),
                "predicted_next": pred,
                "trend_label": tlabel,
                "count": int(len(sub)),
            }
        )
    subject_breakdown.sort(key=lambda x: x["avg_score"])

    # Topic breakdown
    topic_breakdown = []
    for (subj, topic), sub in df.groupby(["subject_display", "topic_display"]):
        topic_breakdown.append(
            {
                "subject": str(subj),
                "topic": str(topic),
                "avg_score": round(float(sub["percentage"].mean()), 1),
                "count": int(len(sub)),
                "below_threshold": int((sub["percentage"] < proficiency_threshold).sum()),
            }
        )
    topic_breakdown.sort(key=lambda x: x["avg_score"])

    # Recent assessments table
    recent_rows = [
        {
            "date": str(r["assessment_date"] or "—"),
            "assessment_name": str(r["period_label"]),
            "subject": str(r["subject_display"]),
            "topic": str(r["topic_display"]),
            "marks_obtained": float(r["marks_obtained"]),
            "max_marks": float(r["max_marks"]),
            "percentage": round(float(r["percentage"]), 1),
        }
        for _, r in df.sort_values(["assessment_date", "id"], ascending=False).head(15).iterrows()
    ]

    # Remarks & interventions linked to this entity
    if has_student_id:
        remarks = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM teacher_remarks WHERE dataset_id = ? AND student_id = ? ORDER BY created_at DESC, id DESC",
                (dataset_id, entity_id),
            ).fetchall()
        ]
        interventions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM interventions WHERE dataset_id = ? AND student_id = ? ORDER BY updated_at DESC, id DESC",
                (dataset_id, entity_id),
            ).fetchall()
        ]
    else:
        remarks = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM teacher_remarks WHERE dataset_id = ? AND target_label = ? ORDER BY created_at DESC, id DESC",
                (dataset_id, profile.get("label", entity_id)),
            ).fetchall()
        ]
        interventions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM interventions WHERE dataset_id = ? AND target_label = ? ORDER BY updated_at DESC, id DESC",
                (dataset_id, profile.get("label", entity_id)),
            ).fetchall()
        ]

    return {
        "profile": profile,
        "timeline": timeline,
        "subject_breakdown": subject_breakdown,
        "topic_breakdown": topic_breakdown,
        "recent_assessments": recent_rows,
        "remarks": remarks,
        "interventions": interventions,
    }


def detect_faculty_training_alerts(
    df: pd.DataFrame,
    schema_flags: dict[str, Any],
    proficiency_threshold: float = 50.0,
    struggling_pct_trigger: float = 45.0,
    min_learners: int = 4,
) -> list[dict[str, Any]]:
    """Detect classes/schools where many learners struggle with the same subject/topic."""
    if df.empty:
        return []

    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    group_cols = ["region_display", "school_id", "school_display", "grade_display", "subject_display", "topic_display"]

    alerts: list[dict[str, Any]] = []
    for key, sub in df.groupby(group_cols, dropna=False):
        region, school_id, school_name, grade, subject, topic = key
        if has_student_id:
            per_learner = sub.groupby("student_id")["percentage"].mean()
            learner_count = int(len(per_learner))
            if learner_count < min_learners:
                continue
            struggling_count = int((per_learner < proficiency_threshold).sum())
            avg_score = round(float(per_learner.mean()), 1)
        else:
            learner_count = int(len(sub))
            if learner_count < min_learners:
                continue
            struggling_count = int((sub["percentage"] < proficiency_threshold).sum())
            avg_score = round(float(sub["percentage"].mean()), 1)

        struggling_pct = round((struggling_count / learner_count) * 100.0, 1)
        if struggling_pct < struggling_pct_trigger:
            continue

        # Distinguish severity
        if struggling_pct >= 65.0 or avg_score < 42.0:
            priority = "Critical"
        elif struggling_pct >= 52.0 or avg_score < 47.0:
            priority = "High"
        else:
            priority = "Moderate"

        module = FACULTY_MODULE_BANK.get(
            str(subject),
            "Differentiated Instruction & Diagnostic Reteaching Workshop",
        )
        specific_rec = f"{module} — Focus: {topic}" if topic != "General Assessment" else module

        # Trend if dates exist
        trend_note = ""
        if schema_flags.get("has_date") and sub["assessment_date"].notna().any():
            by_date = sub.groupby("assessment_date")["percentage"].mean().sort_index()
            if len(by_date) >= 2:
                delta = round(float(by_date.iloc[-1] - by_date.iloc[0]), 1)
                if delta <= -4:
                    trend_note = f"Class score slipped by {abs(delta):.1f} pts over recorded assessments."
                elif delta >= 4:
                    trend_note = f"Showing modest recovery (+{delta:.1f} pts), but still below class target."
                else:
                    trend_note = "Persistently low performance across multiple assessment cycles."

        alerts.append(
            {
                "alert_key": f"{school_id or school_name}|{grade}|{subject}|{topic}",
                "region": str(region),
                "school_id": str(school_id) if school_id is not None and str(school_id) != "nan" else None,
                "school_name": str(school_name),
                "grade": str(grade),
                "subject": str(subject),
                "topic": str(topic),
                "learner_count": learner_count,
                "struggling_count": struggling_count,
                "struggling_pct": struggling_pct,
                "avg_score": avg_score,
                "priority": priority,
                "pattern_type": "Systemic Class-Wide Gap",
                "recommended_module": specific_rec,
                "explanation": (
                    f"{struggling_count} of {learner_count} {'students' if has_student_id else 'assessment records'} "
                    f"({struggling_pct}%) scored below {proficiency_threshold:.0f}% in {topic}. "
                    f"When a large share of the same class struggles together, targeted faculty coaching "
                    f"and shared reteach resources are usually more effective than isolated student tutoring alone."
                ),
                "trend_note": trend_note,
            }
        )

    alerts.sort(key=lambda a: (-a["struggling_pct"], a["avg_score"]))
    return alerts


def compute_dashboard_summary(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    user: dict[str, Any],
    filters: dict[str, Any] | None = None,
    proficiency_threshold: float = 50.0,
    mastery_threshold: float = 75.0,
    at_risk_threshold: float = 45.0,
) -> dict[str, Any]:
    """Build complete Teacher or Admin dashboard analytics bundle."""
    dataset_id = dataset["id"]
    schema_flags = dataset["schema_flags"]
    is_admin = user.get("role") == "admin"

    df = load_filtered_df(
        conn,
        dataset_id,
        user=user,
        filters=filters,
        respect_teacher_scope=not is_admin,
    )

    if df.empty:
        return {
            "empty": True,
            "message": "No assessment records match the current filters or assigned classes.",
            "dataset": dataset,
            "schema_flags": schema_flags,
        }

    avg_score = round(float(df["percentage"].mean()), 1)
    proficiency_rate = round(float((df["percentage"] >= proficiency_threshold).mean() * 100.0), 1)
    mastery_rate = round(float((df["percentage"] >= mastery_threshold).mean() * 100.0), 1)
    total_records = int(len(df))
    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    unique_students = int(df["student_id"].dropna().nunique()) if has_student_id else None

    # Risk profiles
    risk_data = compute_risk_profiles(
        df,
        schema_flags,
        proficiency_threshold=proficiency_threshold,
        at_risk_threshold=at_risk_threshold,
    )

    # Trend over time (by academic year + assessment period)
    trend_series: list[dict[str, Any]] = []
    year_delta = 0.0
    if schema_flags.get("has_date") and df["assessment_date"].notna().any():
        tl = (
            df.groupby(["assessment_date", "period_label"], dropna=False)
            .agg(
                avg_score=("percentage", "mean"),
                prof_rate=("percentage", lambda s: (s >= proficiency_threshold).mean() * 100.0),
                count=("percentage", "size"),
            )
            .reset_index()
            .sort_values("assessment_date")
        )
        trend_series = [
            {
                "label": str(r["period_label"]),
                "date": str(r["assessment_date"]),
                "avg_score": round(float(r["avg_score"]), 1),
                "proficiency_rate": round(float(r["prof_rate"]), 1),
                "count": int(r["count"]),
            }
            for _, r in tl.iterrows()
        ]
        if len(trend_series) >= 2:
            year_delta = round(trend_series[-1]["avg_score"] - trend_series[0]["avg_score"], 1)

    # Subject-wise performance
    subject_stats = []
    for subj, sub in df.groupby("subject_display"):
        s_avg = round(float(sub["percentage"].mean()), 1)
        s_below = round(float((sub["percentage"] < proficiency_threshold).mean() * 100.0), 1)
        s_mastery = round(float((sub["percentage"] >= mastery_threshold).mean() * 100.0), 1)
        subject_stats.append(
            {
                "subject": str(subj),
                "avg_score": s_avg,
                "proficiency_rate": round(100.0 - s_below, 1),
                "struggling_pct": s_below,
                "mastery_rate": s_mastery,
                "count": int(len(sub)),
            }
        )
    subject_stats.sort(key=lambda x: x["avg_score"])

    # Weakest topics (lowest 10)
    topic_stats = []
    for (subj, topic), sub in df.groupby(["subject_display", "topic_display"]):
        topic_stats.append(
            {
                "subject": str(subj),
                "topic": str(topic),
                "avg_score": round(float(sub["percentage"].mean()), 1),
                "struggling_pct": round(float((sub["percentage"] < proficiency_threshold).mean() * 100.0), 1),
                "count": int(len(sub)),
            }
        )
    topic_stats.sort(key=lambda x: x["avg_score"])

    # Region-wise comparison (only meaningful when region exists)
    region_stats = []
    if schema_flags.get("has_region") and df["region"].notna().any():
        for reg, sub in df.groupby("region_display"):
            region_stats.append(
                {
                    "region": str(reg),
                    "avg_score": round(float(sub["percentage"].mean()), 1),
                    "proficiency_rate": round(float((sub["percentage"] >= proficiency_threshold).mean() * 100.0), 1),
                    "struggling_pct": round(float((sub["percentage"] < proficiency_threshold).mean() * 100.0), 1),
                    "count": int(len(sub)),
                    "students": int(sub["student_id"].dropna().nunique()) if has_student_id else None,
                }
            )
        region_stats.sort(key=lambda x: -x["avg_score"])

    # School-wise comparison
    school_stats = []
    if schema_flags.get("has_school_id") and df["school_id"].notna().any():
        for (sid, sname, reg), sub in df.groupby(["school_id", "school_display", "region_display"]):
            school_stats.append(
                {
                    "school_id": str(sid),
                    "school_name": str(sname),
                    "region": str(reg),
                    "avg_score": round(float(sub["percentage"].mean()), 1),
                    "proficiency_rate": round(float((sub["percentage"] >= proficiency_threshold).mean() * 100.0), 1),
                    "struggling_pct": round(float((sub["percentage"] < proficiency_threshold).mean() * 100.0), 1),
                    "students": int(sub["student_id"].dropna().nunique()) if has_student_id else None,
                    "count": int(len(sub)),
                }
            )
        school_stats.sort(key=lambda x: -x["avg_score"])

    # Grade × Subject heatmap matrix
    heatmap_grades = sorted(df["grade_display"].unique().tolist())
    heatmap_subjects = sorted(df["subject_display"].unique().tolist())
    heatmap_cells = []
    for g in heatmap_grades:
        row_vals = {}
        for s in heatmap_subjects:
            sub = df[(df["grade_display"] == g) & (df["subject_display"] == s)]
            row_vals[s] = round(float(sub["percentage"].mean()), 1) if not sub.empty else None
        heatmap_cells.append({"grade": g, "values": row_vals})

    # Optional gender equity breakdown (strictly only when present)
    gender_stats = []
    if schema_flags.get("has_gender") and df["gender"].notna().any():
        for gen, sub in df.dropna(subset=["gender"]).groupby("gender"):
            gender_stats.append(
                {
                    "gender": str(gen),
                    "avg_score": round(float(sub["percentage"].mean()), 1),
                    "proficiency_rate": round(float((sub["percentage"] >= proficiency_threshold).mean() * 100.0), 1),
                    "students": int(sub["student_id"].dropna().nunique()) if has_student_id else None,
                    "count": int(len(sub)),
                }
            )

    # Academic year summary
    year_stats = []
    if df["academic_year"].notna().any():
        for yr, sub in df.dropna(subset=["academic_year"]).groupby("academic_year"):
            year_stats.append(
                {
                    "academic_year": str(yr),
                    "avg_score": round(float(sub["percentage"].mean()), 1),
                    "proficiency_rate": round(float((sub["percentage"] >= proficiency_threshold).mean() * 100.0), 1),
                    "count": int(len(sub)),
                }
            )
        year_stats.sort(key=lambda x: x["academic_year"])

    # Faculty training systemic alerts
    faculty_alerts = detect_faculty_training_alerts(
        df,
        schema_flags,
        proficiency_threshold=proficiency_threshold,
        struggling_pct_trigger=45.0,
    )

    # Interventions effectiveness summary
    if is_admin:
        int_rows = conn.execute(
            "SELECT * FROM interventions WHERE dataset_id = ?",
            (dataset_id,),
        ).fetchall()
    else:
        school_ids = user.get("school_ids") or []
        if school_ids:
            ph = ",".join("?" for _ in school_ids)
            int_rows = conn.execute(
                f"SELECT * FROM interventions WHERE dataset_id = ? AND (school_id IN ({ph}) OR assigned_email = ?)",
                (dataset_id, *school_ids, user.get("email", "")),
            ).fetchall()
        else:
            int_rows = conn.execute(
                "SELECT * FROM interventions WHERE dataset_id = ?",
                (dataset_id,),
            ).fetchall()

    int_list = [dict(r) for r in int_rows]
    gains = [
        r["followup_score"] - r["baseline_score"]
        for r in int_list
        if r.get("baseline_score") is not None and r.get("followup_score") is not None
    ]
    intervention_summary = {
        "total": len(int_list),
        "planned": sum(1 for r in int_list if r["status"] == "planned"),
        "in_progress": sum(1 for r in int_list if r["status"] == "in_progress"),
        "completed": sum(1 for r in int_list if r["status"] == "completed"),
        "measured_count": len(gains),
        "avg_gain": round(float(np.mean(gains)), 1) if gains else None,
    }

    # Class-wise summary for teacher portal
    class_stats = []
    for (sname, grade), sub in df.groupby(["school_display", "grade_display"]):
        class_stats.append(
            {
                "school_name": str(sname),
                "grade": str(grade),
                "avg_score": round(float(sub["percentage"].mean()), 1),
                "proficiency_rate": round(float((sub["percentage"] >= proficiency_threshold).mean() * 100.0), 1),
                "students": int(sub["student_id"].dropna().nunique()) if has_student_id else None,
                "records": int(len(sub)),
            }
        )
    class_stats.sort(key=lambda x: x["avg_score"])

    return {
        "empty": False,
        "dataset": {
            "id": dataset["id"],
            "name": dataset["name"],
            "source_type": dataset["source_type"],
            "row_count": dataset["row_count"],
            "quality_score": dataset["quality_score"],
            "uploaded_at": dataset["uploaded_at"],
        },
        "schema_flags": schema_flags,
        "thresholds": {
            "proficiency": proficiency_threshold,
            "mastery": mastery_threshold,
            "at_risk": at_risk_threshold,
        },
        "kpis": {
            "avg_score": avg_score,
            "proficiency_rate": proficiency_rate,
            "mastery_rate": mastery_rate,
            "total_records": total_records,
            "unique_students": unique_students,
            "year_delta": year_delta,
            "high_risk_count": risk_data["counts"]["high_risk"],
            "watchlist_count": risk_data["counts"]["watchlist"],
            "on_track_count": risk_data["counts"]["on_track"],
            "total_entities": risk_data["counts"]["total"],
            "entity_mode": risk_data["entity_mode"],
            "faculty_alert_count": len(faculty_alerts),
            "weakest_subject": subject_stats[0]["subject"] if subject_stats else "—",
            "weakest_subject_score": subject_stats[0]["avg_score"] if subject_stats else 0.0,
            "weakest_topic": topic_stats[0]["topic"] if topic_stats else "—",
            "weakest_topic_subject": topic_stats[0]["subject"] if topic_stats else "—",
            "weakest_topic_score": topic_stats[0]["avg_score"] if topic_stats else 0.0,
        },
        "trend_series": trend_series,
        "year_stats": year_stats,
        "subject_stats": subject_stats,
        "weak_topics": topic_stats[:12],
        "region_stats": region_stats,
        "school_stats": school_stats,
        "class_stats": class_stats,
        "heatmap": {"grades": heatmap_grades, "subjects": heatmap_subjects, "rows": heatmap_cells},
        "gender_stats": gender_stats,
        "top_alerts": risk_data["profiles"][:8],
        "faculty_alerts_preview": faculty_alerts[:5],
        "intervention_summary": intervention_summary,
    }


def run_what_if_simulation(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    params: dict[str, Any],
) -> dict[str, Any]:
    """Run an explainable What-If Education Simulator on the active dataset's real baseline.

    All intervention effect assumptions are visible, editable, and labeled as hypothetical estimates.
    """
    dataset_id = dataset["id"]
    schema_flags = dataset["schema_flags"]

    scope_filters = {
        "region": params.get("region") or "all",
        "grade": params.get("grade") or "all",
        "subject": params.get("subject") or "all",
        "topic": params.get("topic") or "all",
    }
    df = load_filtered_df(conn, dataset_id, user=None, filters=scope_filters, respect_teacher_scope=False)
    if df.empty:
        return {"empty": True, "message": "No records match the selected simulation scope."}

    prof_thresh = float(params.get("proficiency_threshold", 50.0))
    # Activity levers
    tutoring_hours = float(np.clip(params.get("tutoring_hours", 2.0), 0.0, 8.0))
    resource_allocation = float(np.clip(params.get("resource_allocation", 50.0), 0.0, 100.0)) / 100.0
    remedial_coverage = float(np.clip(params.get("remedial_coverage", 60.0), 0.0, 100.0)) / 100.0
    faculty_training_adoption = float(np.clip(params.get("faculty_training_adoption", 50.0), 0.0, 100.0)) / 100.0
    extra_checkins = float(np.clip(params.get("extra_checkins", 1.0), 0.0, 3.0))

    # User-editable assumed effect parameters (hypothetical — never invented as proven evidence)
    assumed_session_effect = float(np.clip(params.get("assumed_session_effect", 8.5), 0.0, 18.0))
    assumed_resource_effect = float(np.clip(params.get("assumed_resource_effect", 4.0), 0.0, 14.0))
    assumed_faculty_effect = float(np.clip(params.get("assumed_faculty_effect", 6.5), 0.0, 18.0))
    assumed_checkin_effect = float(np.clip(params.get("assumed_checkin_effect", 3.2), 0.0, 12.0))

    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    if has_student_id:
        entity_series = df.groupby(["student_id", "subject_display", "topic_display"])["percentage"].mean().reset_index()
    else:
        entity_series = df[["subject_display", "topic_display", "percentage"]].copy()

    # Compute baseline metrics
    baseline_avg = round(float(df["percentage"].mean()), 1)
    baseline_scores = entity_series["percentage"].values.astype(float)
    baseline_prof_rate = round(float((baseline_scores >= prof_thresh).mean() * 100.0), 1)
    baseline_high_risk_pct = round(float((baseline_scores < (prof_thresh - 5.0)).mean() * 100.0), 1)
    total_learners = int(df["student_id"].dropna().nunique()) if has_student_id else int(len(df))

    subj_struggle = (
        df.groupby("subject_display")["percentage"]
        .apply(lambda s: float((s < prof_thresh).mean()))
        .to_dict()
    )

    # Diminishing-returns hypothetical uplift driven strictly by visible editable assumptions
    session_gain_max = assumed_session_effect * (1.0 - np.exp(-0.52 * tutoring_hours))
    resource_gain_max = assumed_resource_effect * resource_allocation
    checkin_gain = assumed_checkin_effect * (1.0 - np.exp(-0.65 * extra_checkins))
    training_gain_base = assumed_faculty_effect * faculty_training_adoption

    simulated_scores = []
    subj_arr = entity_series["subject_display"].values
    for score, subj in zip(baseline_scores, subj_arr):
        gap = max(0.0, 92.0 - score)
        is_struggling = score < prof_thresh
        is_watchlist = prof_thresh <= score < (prof_thresh + 12.0)

        if is_struggling:
            t_effect = session_gain_max * (0.45 + 0.55 * remedial_coverage)
            r_effect = resource_gain_max * (0.55 + 0.45 * remedial_coverage)
        elif is_watchlist:
            t_effect = session_gain_max * 0.35 * remedial_coverage
            r_effect = resource_gain_max * 0.50
        else:
            t_effect = session_gain_max * 0.12
            r_effect = resource_gain_max * 0.20

        weak_share = subj_struggle.get(subj, 0.2)
        f_effect = training_gain_base * (0.45 + 0.95 * weak_share)
        c_effect = checkin_gain * (1.0 if is_struggling or is_watchlist else 0.45)

        raw_gain = (t_effect + r_effect + f_effect + c_effect) * (gap / 55.0)
        raw_gain = float(np.clip(raw_gain, 0.0, 25.0))
        simulated_scores.append(min(98.5, score + raw_gain))

    sim_arr = np.array(simulated_scores, dtype=float)
    projected_avg = round(float(sim_arr.mean()), 1)
    projected_prof_rate = round(float((sim_arr >= prof_thresh).mean() * 100.0), 1)
    projected_high_risk_pct = round(float((sim_arr < (prof_thresh - 5.0)).mean() * 100.0), 1)

    avg_gain = round(projected_avg - baseline_avg, 1)
    prof_gain = round(projected_prof_rate - baseline_prof_rate, 1)
    risk_reduction = round(baseline_high_risk_pct - projected_high_risk_pct, 1)

    learners_lifted = int(round((prof_gain / 100.0) * total_learners))

    # Subject-wise breakdown
    sim_df = entity_series.copy()
    sim_df["simulated"] = sim_arr
    subject_comparison = []
    for subj, sub in sim_df.groupby("subject_display"):
        b = round(float(sub["percentage"].mean()), 1)
        p = round(float(sub["simulated"].mean()), 1)
        subject_comparison.append(
            {
                "subject": str(subj),
                "baseline_avg": b,
                "projected_avg": p,
                "gain": round(p - b, 1),
            }
        )
    subject_comparison.sort(key=lambda x: -x["gain"])

    # Competency-wise baseline vs projected comparison
    competency_comparison = []
    for (subj, topic), sub in sim_df.groupby(["subject_display", "topic_display"]):
        b = round(float(sub["percentage"].mean()), 1)
        p = round(float(sub["simulated"].mean()), 1)
        competency_comparison.append(
            {
                "subject": str(subj),
                "topic": str(topic),
                "baseline_avg": b,
                "projected_avg": p,
                "gain": round(p - b, 1),
            }
        )
    competency_comparison.sort(key=lambda x: x["baseline_avg"])

    # Risk band shift
    def band_counts(arr: np.ndarray) -> dict[str, float]:
        n = len(arr) or 1
        return {
            "high_risk": round(float((arr < prof_thresh - 5.0).sum() / n * 100.0), 1),
            "watchlist": round(float(((arr >= prof_thresh - 5.0) & (arr < prof_thresh + 10.0)).sum() / n * 100.0), 1),
            "on_track": round(float((arr >= prof_thresh + 10.0).sum() / n * 100.0), 1),
        }

    effort_index = (
        (tutoring_hours / 8.0) * 30
        + resource_allocation * 20
        + remedial_coverage * 20
        + faculty_training_adoption * 20
        + (extra_checkins / 3.0) * 10
    )
    if effort_index < 30:
        effort_tier = "Light / Low Cost"
    elif effort_index < 62:
        effort_tier = "Balanced / Moderate Effort"
    else:
        effort_tier = "Intensive / High Resource"

    scenario_name = str(params.get("scenario_name") or "Custom Scenario")
    assumptions_used = {
        "assumed_session_effect_max_pts": assumed_session_effect,
        "assumed_resource_effect_max_pts": assumed_resource_effect,
        "assumed_faculty_effect_max_pts": assumed_faculty_effect,
        "assumed_checkin_effect_max_pts": assumed_checkin_effect,
        "diminishing_returns": True,
        "cap_max_gain_pts": 25.0,
        "proficiency_threshold_pct": prof_thresh,
    }

    summary_text = (
        f"[{scenario_name}] Hypothetical estimate with {tutoring_hours:.1f} additional session(s)/wk, "
        f"{resource_allocation*100:.0f}% resource allocation, {remedial_coverage*100:.0f}% remedial coverage, "
        f"{faculty_training_adoption*100:.0f}% faculty training coverage, and {int(extra_checkins)} extra check-in(s): "
        f"projected average shifts from {baseline_avg}% to {projected_avg}% (+{avg_gain:.1f} pts), "
        f"potentially lifting ~{max(0, learners_lifted)} {'learners' if has_student_id else 'assessment records'} "
        f"above {prof_thresh:.0f}% proficiency."
    )

    return {
        "empty": False,
        "is_hypothetical": True,
        "scenario_name": scenario_name,
        "disclaimer": "HYPOTHETICAL ESTIMATE — NOT A GUARANTEED PREDICTION. Outcomes depend on editable assumption parameters and real-world implementation quality, not proven causal effects.",
        "assumptions_used": assumptions_used,
        "scope": scope_filters,
        "total_units": total_learners,
        "unit_label": "learners" if has_student_id else "assessment records",
        "effort_tier": effort_tier,
        "effort_index": round(effort_index, 1),
        "baseline": {
            "avg_score": baseline_avg,
            "proficiency_rate": baseline_prof_rate,
            "high_risk_pct": baseline_high_risk_pct,
            "bands": band_counts(baseline_scores),
        },
        "projected": {
            "avg_score": projected_avg,
            "proficiency_rate": projected_prof_rate,
            "high_risk_pct": projected_high_risk_pct,
            "bands": band_counts(sim_arr),
        },
        "deltas": {
            "avg_score_gain": avg_gain,
            "proficiency_gain": prof_gain,
            "risk_reduction": risk_reduction,
            "learners_lifted": max(0, learners_lifted),
        },
        "subject_comparison": subject_comparison,
        "competency_comparison": competency_comparison[:10],
        "summary_text": summary_text,
    }
