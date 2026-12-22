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
    {"key": "student_name", "label": "Student Name", "required": False, "description": "Optional learner name (stored securely; never exposed publicly)."},
    {"key": "grade", "label": "Grade / Class", "required": False, "description": "e.g., Class 10, Grade 7, Year 9."},
    {"key": "section", "label": "Section", "required": False, "description": "e.g., 10-A, 10-B, 10-C, 10-D."},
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
    "student_name": ["student_name", "learner_name", "full_name", "pupil_name", "name"],
    "grade": ["grade", "class", "standard", "std", "year_group", "level", "grade_level", "class_name"],
    "section": ["section", "class_section", "division", "batch", "sec", "group_section", "cohort"],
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
        "Differentiation": [
            "Chain Rule peel-the-layers workshop: color-code outer vs inner functions",
            "Error-analysis clinic: spot missing inner derivative & sign mistakes",
            "Scaffolded 10-question derivative ladder (power -> product -> chain rule)",
        ],
        "Integration": [
            "Substitution-variable matching warm-up before computing integrals",
            "Reverse-differentiation check habit: verify every integral by differentiating back",
            "Visual area-under-the-curve sketches linking definite integrals to intuition",
        ],
        "Matrices": [
            "Row-by-column dot-product visual grid template for multiplication",
            "Dimension compatibility quick-check game before solving",
            "Real-world table-to-matrix encoding mini-task with peer review",
        ],
        "Vectors": [
            "Head-to-tail arrow drawing lab for vector addition and subtraction",
            "Component-splitting checklist (i, j) before magnitude & dot-product problems",
            "Geometry-meets-physics mini scenarios connecting vectors to displacement",
        ],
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


def sanitize_csv_cell(val: Any) -> Any:
    """Prevent CSV formula injection when exporting spreadsheet cells."""
    if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + val
    return val


def inspect_excel_workbook(file_bytes: bytes, filename: str) -> dict[str, Any]:
    """Inspect sheet names, dimensions, and empty row/col counts for .xlsx/.xlsm/.csv files."""
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext in ("csv", "txt"):
        return {"is_excel": False, "sheet_names": ["CSV"], "active_sheet": "CSV", "sheets": []}
    if ext in ("xlsx", "xlsm"):
        if not file_bytes.startswith(b"PK\x03\x04"):
            raise ValueError("Invalid Excel file signature. Please upload a genuine .xlsx/.xlsm workbook.")
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        try:
            sheet_info = []
            for sname in wb.sheetnames:
                ws = wb[sname]
                sheet_info.append({
                    "name": sname,
                    "max_row": int(ws.max_row or 0),
                    "max_col": int(ws.max_column or 0),
                })
            return {
                "is_excel": True,
                "sheet_names": list(wb.sheetnames),
                "active_sheet": wb.sheetnames[0] if wb.sheetnames else "",
                "sheets": sheet_info,
            }
        finally:
            wb.close()
    return {"is_excel": False, "sheet_names": [], "active_sheet": "", "sheets": []}


def parse_tabular_file(
    file_bytes: bytes,
    filename: str,
    sheet_name: str | None = None,
) -> pd.DataFrame:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    buf = io.BytesIO(file_bytes)
    if ext in ("csv", "txt"):
        if b"\x00" in file_bytes[:4096]:
            raise ValueError("This file appears to be binary rather than a plain-text CSV. Please upload a valid UTF-8 CSV or .xlsx file.")
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                buf.seek(0)
                df = pd.read_csv(buf, encoding=enc)
                df = df.dropna(how="all").dropna(axis=1, how="all")
                return df
            except UnicodeDecodeError:
                continue
        raise ValueError("Unable to decode CSV file encoding. Please save it as UTF-8 CSV.")
    elif ext in ("xlsx", "xlsm"):
        if not file_bytes.startswith(b"PK\x03\x04"):
            raise ValueError("Invalid Excel file signature. Please upload a genuine .xlsx workbook.")
        try:
            target_sheet = sheet_name if sheet_name else 0
            df = pd.read_excel(buf, sheet_name=target_sheet, engine="openpyxl")
            df = df.dropna(how="all").dropna(axis=1, how="all")
            return df
        except ValueError as exc:
            raise ValueError(f"Unable to read sheet '{sheet_name}': {exc}") from exc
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
    file_sha256: str = "",
    sheet_name: str = "",
    sheet_names: list[str] | None = None,
    original_file_path: str = "",
    provenance: str = "school_upload",
    allow_duplicate_file: bool = False,
) -> dict[str, Any]:
    """Normalize, validate, transactionally commit dataset, and auto-generate analytics snapshots."""
    if file_sha256 and not allow_duplicate_file:
        dup = conn.execute(
            "SELECT id, name, uploaded_at FROM datasets WHERE file_sha256 = ? AND sheet_name = ? LIMIT 1",
            (file_sha256, sheet_name or ""),
        ).fetchone()
        if dup:
            raise ValueError(
                f"This exact file (sheet '{sheet_name or 'default'}') was already imported as '{dup['name']}' on {str(dup['uploaded_at'])[:10]} (Dataset #{dup['id']})."
            )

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
        "has_student_name": False,
        "has_grade": False,
        "has_section": False,
        "has_school_id": False,
        "has_region": False,
        "has_subject": False,
        "has_topic": False,
        "has_assessment_name": False,
        "has_date": False,
        "has_gender": False,
        "has_attendance": False,
    }

    # Pre-parse dates vectorized for large datasets
    date_col = clean_map.get("assessment_date")
    parsed_dates_list: list[str | None] = [None] * len(df_work)
    acad_years_list: list[str | None] = [None] * len(df_work)
    if date_col:
        dt_series = pd.to_datetime(df_work[date_col], errors="coerce", format="mixed")
        parsed_dates_list = [d.strftime("%Y-%m-%d") if pd.notna(d) else None for d in dt_series]
        acad_years_list = [_derive_academic_year(pd_s) if pd_s else None for pd_s in parsed_dates_list]

    raw_rows = df_work.to_dict("records")
    for idx, row in enumerate(raw_rows):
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
        student_name = get_field("student_name")
        grade = get_field("grade")
        section = get_field("section")
        school_id = get_field("school_id")
        school_name = get_field("school_name") or school_id
        region = get_field("region")
        subject = get_field("subject")
        topic = get_field("topic")
        assessment_name = get_field("assessment_name")
        gender = get_field("gender")
        parsed_date = parsed_dates_list[idx]
        acad_year = acad_years_list[idx]

        if student_id:
            seen_flags["has_student_id"] = True
        if student_name:
            seen_flags["has_student_name"] = True
        if grade:
            seen_flags["has_grade"] = True
        if section:
            seen_flags["has_section"] = True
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
            f"{student_id}|{grade}|{section}|{school_id}|{subject}|{topic}|{assessment_name}|{parsed_date}|{marks_val}|{max_val}".encode()
        ).hexdigest()

        records_to_insert.append(
            (
                None,
                student_id,
                student_name,
                grade,
                section,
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
                sheet_name or "",
                row_hash,
            )
        )

    if not records_to_insert:
        raise ValueError("No valid assessment records remained after validation rules were applied.")

    prev_ver_row = conn.execute(
        "SELECT COALESCE(MAX(version), 0) FROM datasets WHERE LOWER(name) = LOWER(?)",
        ((dataset_name.strip() or file_name),),
    ).fetchone()
    next_version = int(prev_ver_row[0] or 0) + 1

    if activate:
        conn.execute("UPDATE datasets SET is_active = 0")

    now = utc_now()
    cursor = conn.execute(
        """
        INSERT INTO datasets (
            name, description, source_type, file_name, uploaded_by, uploaded_at,
            row_count, skipped_rows, duplicate_count, quality_score,
            warnings_json, missing_summary_json, column_mapping_json, schema_flags_json,
            file_sha256, version, sheet_name, sheet_names_json, provenance, original_file_path, is_active
        ) VALUES (?, ?, 'uploaded', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            file_sha256 or "",
            next_version,
            sheet_name or "",
            json.dumps(sheet_names or []),
            provenance,
            original_file_path or "",
            1 if activate else 0,
        ),
    )
    dataset_id = int(cursor.lastrowid)

    conn.executemany(
        """
        INSERT INTO assessments (
            dataset_id, student_id, student_name, grade, section, school_id, school_name, region,
            subject, topic, assessment_name, assessment_date, academic_year,
            marks_obtained, max_marks, percentage, gender, sheet_name, row_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [(dataset_id, *r[1:]) for r in records_to_insert],
    )

    from .database import serialize_dataset

    row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
    ds_obj = serialize_dataset(row)
    summary_bundle = compute_auto_analytics_bundle(conn, ds_obj)
    conn.execute(
        "UPDATE datasets SET record_summary_json = ? WHERE id = ?",
        (json.dumps(summary_bundle["record_summary"]), dataset_id),
    )
    row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
    return serialize_dataset(row)


def compute_auto_analytics_bundle(conn: sqlite3.Connection, dataset: dict[str, Any]) -> dict[str, Any]:
    """Automatically calculate & persist reproducible analytics snapshots right after dataset import."""
    ds_id = dataset["id"]
    admin_user = {"role": "admin", "email": "system@edulert", "school_ids": [], "grades": [], "subjects": []}
    class_view = compute_class_management_view(conn, dataset, admin_user, filters={})
    overall_view = compute_overall_analysis(conn, dataset, admin_user, filters={})
    now = utc_now()

    record_summary = {
        "row_count": int(dataset.get("row_count") or 0),
        "avg_score": overall_view["kpis"]["avg_score"] if not overall_view.get("empty") else None,
        "unique_students": overall_view["kpis"]["unique_students"] if not overall_view.get("empty") else 0,
        "high_risk_count": overall_view["kpis"]["high_risk_count"] if not overall_view.get("empty") else 0,
        "weakest_topic": overall_view["kpis"]["weakest_topic"] if not overall_view.get("empty") else None,
        "completeness_pct": overall_view["kpis"]["completeness_pct"] if not overall_view.get("empty") else 0.0,
        "grades": [g["grade"] for g in class_view["catalog"]["available_grades"]],
        "sections": class_view["catalog"]["available_sections"],
        "subjects": class_view["catalog"]["available_subjects"],
        "has_class_10": class_view["catalog"]["has_class_10"],
        "weekly_cadence": overall_view["weekly"]["cadence"] if not overall_view.get("empty") else "none",
    }

    for stype, payload in (
        ("class_management", class_view),
        ("overall_analysis", overall_view),
    ):
        conn.execute(
            """
            INSERT INTO analytics_snapshots (dataset_id, snapshot_type, scope_key, payload_json, computed_at)
            VALUES (?, ?, 'all', ?, ?)
            ON CONFLICT(dataset_id, snapshot_type, scope_key)
            DO UPDATE SET payload_json = excluded.payload_json, computed_at = excluded.computed_at
            """,
            (ds_id, stype, json.dumps(payload), now),
        )

    return {"record_summary": record_summary, "computed_at": now}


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
        # Strip wildcard values like "All" / "*" so they mean unrestricted instead of literal SQL match
        def _clean_scope(vals: list[str]) -> list[str]:
            return [v for v in (vals or []) if str(v).strip().lower() not in ("", "all", "*")]

        school_ids = _clean_scope(user.get("school_ids") or [])
        grades = _clean_scope(user.get("grades") or [])
        subjects = _clean_scope(user.get("subjects") or [])

        ds_row = conn.execute("SELECT schema_flags_json FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        flags = json.loads(ds_row[0] or "{}") if ds_row else {}

        # Direct Teacher <-> Student assignment takes priority when configured by Admin
        assigned_sids: list[str] = []
        if user.get("id") and flags.get("has_student_id"):
            try:
                rows_tsa = conn.execute(
                    "SELECT student_id FROM teacher_student_assignments WHERE teacher_user_id = ?",
                    (user["id"],),
                ).fetchall()
                assigned_sids = [str(r[0]) for r in rows_tsa if r[0]]
            except Exception:
                assigned_sids = []

        if assigned_sids:
            ph = ",".join("?" for _ in assigned_sids)
            clauses.append(f"student_id IN ({ph})")
            params.extend(assigned_sids)
        else:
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

    for col in ("region", "school_id", "grade", "section", "subject", "topic", "assessment_name", "academic_year", "gender"):
        val = filters.get(col)
        if val and val != "all":
            clauses.append(f"{col} = ?")
            params.append(val)

    sql = f"SELECT * FROM assessments WHERE {' AND '.join(clauses)}"
    df = pd.read_sql_query(sql, conn, params=params)
    if not df.empty:
        df["percentage"] = pd.to_numeric(df["percentage"], errors="coerce").fillna(0.0)
        if "section" not in df.columns:
            df["section"] = None
        df["section_display"] = df["section"].fillna("Unassigned Section")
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
        "sections": uniq("section"),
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
        "equity_insights": compute_equity_insights(gender_stats, region_stats),
        "data_completeness": compute_data_completeness(df, schema_flags),
        "top_alerts": risk_data["profiles"][:8],
        "faculty_alerts_preview": faculty_alerts[:5],
        "intervention_summary": intervention_summary,
    }


def compute_data_completeness(df: pd.DataFrame, schema_flags: dict[str, Any]) -> dict[str, Any]:
    """Compute honest per-field completeness percentages without fabricating missing values."""
    total = int(len(df))
    if total == 0:
        return {"overall_pct": 0.0, "total_records": 0, "fields": []}

    def _pct(col: str, flag: str | None = None) -> tuple[float, int]:
        if flag and not schema_flags.get(flag, False):
            return 0.0, 0
        if col not in df.columns:
            return 0.0, 0
        series = df[col]
        valid = int(series.notna().sum() - series.astype(str).str.strip().isin(["", "nan", "None", "null"]).sum())
        valid = max(0, min(total, valid))
        return round(valid / total * 100.0, 1), valid

    field_defs = [
        ("Student ID", "student_id", "has_student_id", True),
        ("Assessment Scores", "percentage", None, True),
        ("Subject", "subject", "has_subject", True),
        ("Topic / Competency", "topic", "has_topic", True),
        ("Assessment Date", "assessment_date", "has_date", False),
        ("Grade / Class", "grade", "has_grade", True),
        ("Section", "section", "has_section", False),
        ("School", "school_id", "has_school_id", False),
        ("Region / District", "region", "has_region", False),
        ("Gender (Equity)", "gender", "has_gender", False),
        ("Attendance", "attendance", "has_attendance", False),
    ]
    fields = []
    core_vals = []
    for label, col, flag, is_core in field_defs:
        pct, count = _pct(col, flag)
        status = "complete" if pct >= 95 else ("partial" if pct > 0 else "missing")
        fields.append({
            "label": label,
            "column": col,
            "pct": pct,
            "filled_count": count,
            "total_count": total,
            "status": status,
            "core": is_core,
        })
        if is_core:
            core_vals.append(pct)

    overall_pct = round(float(np.mean(core_vals)), 1) if core_vals else 0.0
    return {
        "overall_pct": overall_pct,
        "total_records": total,
        "fields": fields,
        "note": "Missing optional columns (such as attendance) are reported honestly and never invented.",
    }


def compute_equity_insights(
    gender_stats: list[dict[str, Any]],
    region_stats: list[dict[str, Any]],
) -> dict[str, Any]:
    """Summarize gender and regional equity gaps in plain language."""
    gender_gap = None
    region_gap = None
    notes: list[str] = []

    if len(gender_stats) >= 2:
        ordered = sorted(gender_stats, key=lambda x: x["avg_score"], reverse=True)
        hi, lo = ordered[0], ordered[-1]
        gender_gap = round(float(hi["avg_score"] - lo["avg_score"]), 1)
        if gender_gap >= 5.0:
            notes.append(
                f"Gender equity gap of {gender_gap:.1f} pts ({hi['gender']}: {hi['avg_score']}% vs {lo['gender']}: {lo['avg_score']}%). Review targeted support for equity."
            )
        else:
            notes.append(
                f"Scores across recorded genders are within {gender_gap:.1f} pts ({hi['gender']}: {hi['avg_score']}% vs {lo['gender']}: {lo['avg_score']}%)."
            )

    if len(region_stats) >= 2:
        ordered = sorted(region_stats, key=lambda x: x["avg_score"], reverse=True)
        hi, lo = ordered[0], ordered[-1]
        region_gap = round(float(hi["avg_score"] - lo["avg_score"]), 1)
        if region_gap >= 5.0:
            notes.append(
                f"Regional gap of {region_gap:.1f} pts between {hi['region']} ({hi['avg_score']}%) and {lo['region']} ({lo['avg_score']}%). Prioritize resources accordingly."
            )
        else:
            notes.append(
                f"Regional performance is closely balanced ({region_gap:.1f} pt spread from {lo['region']} to {hi['region']})."
            )

    return {
        "gender_gap_pts": gender_gap,
        "region_gap_pts": region_gap,
        "notes": notes,
        "has_signal": bool(notes),
    }


def compute_learning_gap_groups(
    df: pd.DataFrame,
    schema_flags: dict[str, Any],
    proficiency_threshold: float = 55.0,
) -> dict[str, Any]:
    """Group students (or class groups if Student ID is absent) by shared weak topics."""
    if df.empty:
        return {"entity_mode": "student", "groups": [], "total_groups": 0, "total_flagged_learners": 0}

    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    has_topic = bool(schema_flags.get("has_topic") and df["topic"].notna().any())
    work = df.copy()
    work["subject_display"] = work["subject"].fillna("General")
    work["topic_display"] = work["topic"].fillna(work["subject_display"]) if has_topic else work["subject_display"]
    work["grade_display"] = work["grade"].fillna("All Grades")
    work["school_display"] = work["school_name"].fillna(work["school_id"].fillna("School"))
    work["school_id_display"] = work["school_id"].fillna("")
    work["region_display"] = work["region"].fillna("")

    entity_col = "student_id" if has_student_id else None
    groups: list[dict[str, Any]] = []
    flagged_entities_all: set[str] = set()

    if has_student_id:
        valid = work[work["student_id"].notna()].copy()
        stu_topic = (
            valid.groupby(["student_id", "subject_display", "topic_display", "grade_display", "school_id_display", "school_display", "region_display"])["percentage"]
            .mean()
            .reset_index()
        )
        total_by_topic = (
            stu_topic.groupby(["subject_display", "topic_display"])["student_id"]
            .nunique()
            .to_dict()
        )
        struggling = stu_topic[stu_topic["percentage"] < proficiency_threshold]
        for (subj, topic), sub in struggling.groupby(["subject_display", "topic_display"]):
            members = (
                sub.sort_values("percentage")
                .groupby("student_id", as_index=False)
                .agg(
                    avg_score=("percentage", "mean"),
                    grade=("grade_display", "first"),
                    school_id=("school_id_display", "first"),
                    school_name=("school_display", "first"),
                    region=("region_display", "first"),
                )
            )
            if len(members) < 2:
                continue
            member_list = []
            for _, r in members.iterrows():
                sid = str(r["student_id"])
                flagged_entities_all.add(sid)
                member_list.append({
                    "student_id": sid,
                    "avg_score": round(float(r["avg_score"]), 1),
                    "grade": str(r["grade"]),
                    "school_id": str(r["school_id"]),
                    "school_name": str(r["school_name"]),
                    "region": str(r["region"]),
                })
            avg_score = round(float(members["avg_score"].mean()), 1)
            total_tested = int(total_by_topic.get((subj, topic), len(members)))
            share_pct = round(len(members) / max(1, total_tested) * 100.0, 1)
            severity = "HIGH" if (avg_score < 42 or share_pct >= 40) else ("MEDIUM" if (avg_score < 50 or share_pct >= 25) else "LOW")
            top_school = members["school_id"].mode().iloc[0] if not members["school_id"].empty else ""
            top_grade = members["grade"].mode().iloc[0] if not members["grade"].empty else ""
            top_region = members["region"].mode().iloc[0] if not members["region"].empty else ""
            groups.append({
                "group_id": f"{subj}__{topic}".lower().replace(" ", "-"),
                "group_name": f"{topic} Support Group",
                "subject": str(subj),
                "topic": str(topic),
                "grade": str(top_grade),
                "school_id": str(top_school),
                "region": str(top_region),
                "learner_count": int(len(member_list)),
                "total_tested": total_tested,
                "share_pct": share_pct,
                "avg_score": avg_score,
                "severity": severity,
                "members": member_list[:30],
                "member_ids": [m["student_id"] for m in member_list],
                "recommended_activities": _recommended_activities(str(subj), str(topic)),
                "rationale": f"{len(member_list)} students scored below {proficiency_threshold:.0f}% (group avg {avg_score}%) in {topic}. Grouping them enables targeted small-group practice.",
            })
    else:
        # Group-level fallback when student IDs are absent
        cls_topic = (
            work.groupby(["school_display", "school_id_display", "grade_display", "region_display", "subject_display", "topic_display"])["percentage"]
            .agg(["mean", "count"])
            .reset_index()
        )
        struggling = cls_topic[cls_topic["mean"] < proficiency_threshold]
        for (subj, topic), sub in struggling.groupby(["subject_display", "topic_display"]):
            avg_score = round(float(sub["mean"].mean()), 1)
            severity = "HIGH" if avg_score < 42 else ("MEDIUM" if avg_score < 50 else "LOW")
            members = [
                {
                    "student_id": f"{r['school_display']} · {r['grade_display']}",
                    "avg_score": round(float(r["mean"]), 1),
                    "grade": str(r["grade_display"]),
                    "school_id": str(r["school_id_display"]),
                    "school_name": str(r["school_display"]),
                    "region": str(r["region_display"]),
                }
                for _, r in sub.sort_values("mean").iterrows()
            ]
            groups.append({
                "group_id": f"{subj}__{topic}".lower().replace(" ", "-"),
                "group_name": f"{topic} Class Cohort",
                "subject": str(subj),
                "topic": str(topic),
                "grade": members[0]["grade"] if members else "",
                "school_id": members[0]["school_id"] if members else "",
                "region": members[0]["region"] if members else "",
                "learner_count": int(len(members)),
                "total_tested": int(len(members)),
                "share_pct": 100.0,
                "avg_score": avg_score,
                "severity": severity,
                "members": members,
                "member_ids": [m["student_id"] for m in members],
                "recommended_activities": _recommended_activities(str(subj), str(topic)),
                "rationale": f"Student IDs are not in this dataset, so {len(members)} class cohort(s) averaging {avg_score}% in {topic} are grouped for targeted reteaching.",
            })

    sev_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    groups.sort(key=lambda g: (sev_rank.get(g["severity"], 3), -g["learner_count"], g["avg_score"]))
    return {
        "entity_mode": "student" if has_student_id else "group",
        "threshold": proficiency_threshold,
        "groups": groups,
        "total_groups": len(groups),
        "total_flagged_learners": len(flagged_entities_all) if has_student_id else sum(g["learner_count"] for g in groups),
    }


def compute_student_portal_overview(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    student_id: str,
) -> dict[str, Any]:
    """Build an encouraging, strictly self-scoped Student Portal payload."""
    rows = conn.execute(
        """
        SELECT subject, topic, assessment_name, assessment_date, academic_year,
               marks_obtained, max_marks, percentage, grade, school_id, school_name, region
        FROM assessments
        WHERE dataset_id = ? AND student_id = ?
        ORDER BY assessment_date ASC, id ASC
        """,
        (dataset["id"], student_id),
    ).fetchall()
    if not rows:
        return {"empty": True, "student_id": student_id, "message": "No assessment records are linked to this student ID in the active dataset."}

    df = pd.DataFrame([dict(r) for r in rows])
    grade = str(df["grade"].dropna().iloc[-1]) if df["grade"].notna().any() else "—"
    school_name = str(df["school_name"].dropna().iloc[-1]) if df["school_name"].notna().any() else "Your School"
    school_id = str(df["school_id"].dropna().iloc[-1]) if df["school_id"].notna().any() else ""
    region = str(df["region"].dropna().iloc[-1]) if df["region"].notna().any() else ""

    # Anonymous grade-level peer average (no other student IDs exposed)
    peer_row = conn.execute(
        "SELECT AVG(percentage) FROM assessments WHERE dataset_id = ? AND grade = ? AND school_id = ?",
        (dataset["id"], grade, school_id),
    ).fetchone()
    peer_avg = round(float(peer_row[0]), 1) if peer_row and peer_row[0] is not None else None

    overall_avg = round(float(df["percentage"].mean()), 1)
    # Longitudinal trend grouped by assessment period
    trend_series = []
    if df["assessment_date"].notna().any():
        grp = (
            df.dropna(subset=["assessment_date"])
            .groupby(["assessment_date", "assessment_name"], as_index=False)["percentage"]
            .mean()
            .sort_values("assessment_date")
        )
        for _, r in grp.iterrows():
            trend_series.append({
                "date": str(r["assessment_date"])[:10],
                "label": str(r["assessment_name"] or r["assessment_date"])[:18],
                "score": round(float(r["percentage"]), 1),
            })

    scores_seq = [t["score"] for t in trend_series] if trend_series else df["percentage"].tolist()
    predicted_next, trend_slope, trend_label, confidence = _predict_next_score(scores_seq)
    recent_delta = round(scores_seq[-1] - scores_seq[0], 1) if len(scores_seq) >= 2 else 0.0

    # Subject mastery
    subject_stats = []
    for subj, sub in df.groupby(df["subject"].fillna("General")):
        avg = round(float(sub["percentage"].mean()), 1)
        level = "Strong" if avg >= 70 else ("Building" if avg >= 50 else "Focus Area")
        subject_stats.append({
            "subject": str(subj),
            "avg_score": avg,
            "assessments": int(len(sub)),
            "level": level,
        })
    subject_stats.sort(key=lambda x: x["avg_score"])

    # Topic breakdown with friendly practice tips
    topic_stats = []
    for (subj, topic), sub in df.groupby([df["subject"].fillna("General"), df["topic"].fillna(df["subject"].fillna("General"))]):
        avg = round(float(sub["percentage"].mean()), 1)
        priority = "HIGH" if avg < 45 else ("MEDIUM" if avg < 62 else "LOW")
        topic_stats.append({
            "subject": str(subj),
            "topic": str(topic),
            "avg_score": avg,
            "assessments": int(len(sub)),
            "priority": priority,
            "latest_score": round(float(sub["percentage"].iloc[-1]), 1),
            "practice_tips": _recommended_activities(str(subj), str(topic)),
        })
    topic_stats.sort(key=lambda x: x["avg_score"])

    # Personal assigned interventions (no teacher internal notes leaked beyond helpful fields)
    int_rows = conn.execute(
        """
        SELECT id, activity_title, strategy_type, subject, topic, status, priority,
               revision_materials, practice_exercises, remedial_sessions,
               baseline_score, followup_score, due_date, updated_at
        FROM interventions
        WHERE dataset_id = ? AND student_id = ?
        ORDER BY updated_at DESC
        """,
        (dataset["id"], student_id),
    ).fetchall()
    interventions = []
    for r in int_rows:
        d = dict(r)
        gain = None
        if d.get("baseline_score") is not None and d.get("followup_score") is not None:
            gain = round(float(d["followup_score"]) - float(d["baseline_score"]), 1)
        d["gain"] = gain
        interventions.append(d)

    # Recent encouraging remarks shared for this student
    rem_rows = conn.execute(
        """
        SELECT author_name, subject, topic, tag, remark, created_at
        FROM teacher_remarks
        WHERE dataset_id = ? AND student_id = ?
        ORDER BY created_at DESC LIMIT 8
        """,
        (dataset["id"], student_id),
    ).fetchall()
    remarks = [dict(r) for r in rem_rows]

    # Recent assessment log
    recent_assessments = []
    for _, r in df.tail(10).iloc[::-1].iterrows():
        recent_assessments.append({
            "assessment_name": str(r["assessment_name"] or "Assessment"),
            "date": str(r["assessment_date"])[:10] if r["assessment_date"] else "—",
            "subject": str(r["subject"] or "—"),
            "topic": str(r["topic"] or "—"),
            "marks": f"{r['marks_obtained']:.0f}/{r['max_marks']:.0f}",
            "percentage": round(float(r["percentage"]), 1),
        })

    return {
        "empty": False,
        "dataset": {"name": dataset["name"], "source_type": dataset["source_type"]},
        "student": {
            "student_id": student_id,
            "grade": grade,
            "school_name": school_name,
            "region": region,
            "overall_avg": overall_avg,
            "peer_avg": peer_avg,
            "predicted_next": predicted_next,
            "trend_label": trend_label,
            "recent_delta": recent_delta,
            "confidence": confidence,
            "total_assessments": int(len(df)),
            "strongest_subject": subject_stats[-1]["subject"] if subject_stats else "—",
            "strongest_score": subject_stats[-1]["avg_score"] if subject_stats else 0.0,
            "focus_topic": topic_stats[0]["topic"] if topic_stats else "—",
            "focus_subject": topic_stats[0]["subject"] if topic_stats else "—",
            "focus_score": topic_stats[0]["avg_score"] if topic_stats else 0.0,
        },
        "trend_series": trend_series,
        "subject_stats": subject_stats,
        "topic_stats": topic_stats,
        "focus_topics": [t for t in topic_stats if t["priority"] in ("HIGH", "MEDIUM")][:6],
        "interventions": interventions,
        "remarks": remarks,
        "recent_assessments": recent_assessments,
        "data_note": "Your progress is calculated strictly from your recorded assessments. Missing attendance or personal info is never invented.",
    }


# ---------------------------------------------------------------------------
# Class Management (Class 10: 10-A, 10-B, 10-C, 10-D) & Consolidated Overall Analysis
# ---------------------------------------------------------------------------

REQUIRED_CLASS = "Class 10"
REQUIRED_SECTIONS = ["10-A", "10-B", "10-C", "10-D"]


def _severity_label(avg_score: float, struggling_pct: float) -> str:
    if avg_score < 45 or struggling_pct >= 50:
        return "HIGH"
    if avg_score < 58 or struggling_pct >= 30:
        return "MEDIUM"
    return "LOW"


def _compute_scope_catalog(
    conn: sqlite3.Connection,
    dataset_id: int,
    user: dict[str, Any],
) -> dict[str, Any]:
    """Summarize actual grades & sections present in the DB alongside required Class 10 sections."""
    base_df = load_filtered_df(conn, dataset_id, user=user, filters={}, respect_teacher_scope=(user.get("role") == "teacher"))
    if base_df.empty:
        base_df = load_filtered_df(conn, dataset_id, user=None, filters={}, respect_teacher_scope=False)

    has_section = bool(not base_df.empty and "section" in base_df.columns and base_df["section"].notna().any())
    has_student_id = bool(not base_df.empty and "student_id" in base_df.columns and base_df["student_id"].notna().any())

    # Required Class 10 section cards (strictly from real records — zero fabricated rows)
    section_cards = []
    class10_df = base_df[base_df["grade"].astype(str).str.lower() == REQUIRED_CLASS.lower()] if not base_df.empty else pd.DataFrame()
    for sec in REQUIRED_SECTIONS:
        if has_section and not base_df.empty:
            sec_df = base_df[base_df["section"].astype(str).str.upper() == sec.upper()]
            if not class10_df.empty:
                sec_in_10 = class10_df[class10_df["section"].astype(str).str.upper() == sec.upper()]
                if not sec_in_10.empty:
                    sec_df = sec_in_10
        else:
            sec_df = pd.DataFrame()
        section_cards.append({
            "section": sec,
            "class_name": REQUIRED_CLASS,
            "available": bool(not sec_df.empty),
            "record_count": int(len(sec_df)),
            "student_count": int(sec_df["student_id"].dropna().nunique()) if (not sec_df.empty and has_student_id) else 0,
            "avg_score": round(float(sec_df["percentage"].mean()), 1) if not sec_df.empty else None,
        })

    available_grades = []
    if not base_df.empty and "grade" in base_df.columns:
        for g, sub in base_df.dropna(subset=["grade"]).groupby("grade"):
            available_grades.append({
                "grade": str(g),
                "record_count": int(len(sub)),
                "student_count": int(sub["student_id"].dropna().nunique()) if has_student_id else 0,
                "avg_score": round(float(sub["percentage"].mean()), 1),
            })
        available_grades.sort(key=lambda x: x["grade"])

    available_sections = (
        sorted({str(v) for v in base_df["section"].dropna().unique() if str(v).strip()})
        if has_section
        else []
    )
    available_subjects = (
        sorted({str(v) for v in base_df["subject"].dropna().unique() if str(v).strip()})
        if not base_df.empty and "subject" in base_df.columns
        else []
    )
    return {
        "required_class": REQUIRED_CLASS,
        "required_sections": REQUIRED_SECTIONS,
        "section_cards": section_cards,
        "has_class_10": bool(not class10_df.empty),
        "has_section_column": has_section,
        "available_grades": available_grades,
        "available_sections": available_sections,
        "available_subjects": available_subjects,
    }


def compute_class_management_view(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    user: dict[str, Any],
    filters: dict[str, Any] | None = None,
    proficiency_threshold: float = 50.0,
) -> dict[str, Any]:
    """Class Management payload for Class 10 (10-A..10-D) plus all existing DB grades."""
    filters = dict(filters or {})
    catalog = _compute_scope_catalog(conn, dataset["id"], user)
    df = load_filtered_df(
        conn,
        dataset["id"],
        user=user,
        filters=filters,
        respect_teacher_scope=(user.get("role") == "teacher"),
    )

    if df.empty:
        selected_grade = filters.get("grade") or "all"
        selected_section = filters.get("section") or "all"
        avail_names = ", ".join(g["grade"] for g in catalog["available_grades"]) or "none"
        msg_parts = []
        if selected_grade != "all" and selected_section != "all":
            msg_parts.append(f"No assessment records found for {selected_grade} — Section {selected_section}.")
        elif selected_grade != "all":
            msg_parts.append(f"No assessment records found for {selected_grade}.")
        elif selected_section != "all":
            msg_parts.append(f"No assessment records found for Section {selected_section}.")
        else:
            msg_parts.append("No assessment records match the selected filters.")
        msg_parts.append(
            f"The active dataset currently contains records for: {avail_names}"
            + (" (with sections: " + ", ".join(catalog["available_sections"]) + ")." if catalog["available_sections"] else " (no 'section' column populated yet).")
        )
        msg_parts.append("No synthetic student data has been fabricated. Upload a CSV/Excel file with Class 10 / Section columns or select an existing class to inspect real records.")
        return {
            "empty": True,
            "message": " ".join(msg_parts),
            "catalog": catalog,
            "filters": filters,
            "dataset": {"id": dataset["id"], "name": dataset["name"], "source_type": dataset["source_type"]},
            "subjects": [],
            "topics": [],
            "students": [],
            "summary": None,
        }

    schema_flags = dataset["schema_flags"]
    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    has_date = bool(schema_flags.get("has_date") and df["assessment_date"].notna().any())

    # Available subjects inside current class/section scope (ignoring subject/topic filter for subject cards)
    scope_no_subj = {k: v for k, v in filters.items() if k not in ("subject", "topic")}
    scope_df = load_filtered_df(
        conn, dataset["id"], user=user, filters=scope_no_subj,
        respect_teacher_scope=(user.get("role") == "teacher"),
    )
    if scope_df.empty:
        scope_df = df

    subject_cards = []
    for subj, sub in scope_df.groupby("subject_display"):
        avg = round(float(sub["percentage"].mean()), 1)
        prof = round(float((sub["percentage"] >= proficiency_threshold).mean() * 100.0), 1)
        topic_means = sub.groupby("topic_display")["percentage"].mean().sort_values()
        weakest_t = str(topic_means.index[0]) if len(topic_means) else "—"
        weakest_s = round(float(topic_means.iloc[0]), 1) if len(topic_means) else 0.0
        subject_cards.append({
            "subject": str(subj),
            "avg_score": avg,
            "proficiency_rate": prof,
            "record_count": int(len(sub)),
            "student_count": int(sub["student_id"].dropna().nunique()) if has_student_id else 0,
            "topic_count": int(sub["topic_display"].nunique()),
            "weakest_topic": weakest_t,
            "weakest_topic_score": weakest_s,
        })
    subject_cards.sort(key=lambda x: x["avg_score"])

    # Topic-wise analysis for selected subject/filters
    topics = []
    for (subj, topic), sub in df.groupby(["subject_display", "topic_display"]):
        avg = round(float(sub["percentage"].mean()), 1)
        struggling_count = int((sub["percentage"] < proficiency_threshold).sum())
        struggling_pct = round(struggling_count / max(1, len(sub)) * 100.0, 1)
        trend_delta = None
        if has_date:
            dsub = sub.dropna(subset=["assessment_date"]).sort_values("assessment_date")
            by_d = dsub.groupby("assessment_date")["percentage"].mean()
            if len(by_d) >= 2:
                trend_delta = round(float(by_d.iloc[-1] - by_d.iloc[0]), 1)
        topics.append({
            "subject": str(subj),
            "topic": str(topic),
            "avg_score": avg,
            "min_score": round(float(sub["percentage"].min()), 1),
            "max_score": round(float(sub["percentage"].max()), 1),
            "struggling_count": struggling_count,
            "struggling_pct": struggling_pct,
            "severity": _severity_label(avg, struggling_pct),
            "record_count": int(len(sub)),
            "student_count": int(sub["student_id"].dropna().nunique()) if has_student_id else 0,
            "trend_delta": trend_delta,
        })
    topics.sort(key=lambda x: (x["avg_score"], -x["struggling_pct"]))

    # Student roster in current selection
    students = []
    if has_student_id:
        risk_data = compute_risk_profiles(df, schema_flags, at_risk_threshold=45.0)
        for p in risk_data["profiles"][:120]:
            students.append({
                "student_id": p["entity_id"],
                "label": p["label"],
                "grade": p["grade"],
                "school_name": p["school_name"],
                "avg_score": p["current_avg"],
                "predicted_next": p["predicted_next"],
                "trend_label": p["trend_label"],
                "risk_level": p["risk_level"],
                "weakest_topic": p["weakest_topic"],
                "weakest_subject": p["weakest_topic_subject"],
            })

    return {
        "empty": False,
        "dataset": {"id": dataset["id"], "name": dataset["name"], "source_type": dataset["source_type"]},
        "catalog": catalog,
        "filters": filters,
        "summary": {
            "avg_score": round(float(df["percentage"].mean()), 1),
            "proficiency_rate": round(float((df["percentage"] >= proficiency_threshold).mean() * 100.0), 1),
            "record_count": int(len(df)),
            "student_count": int(df["student_id"].dropna().nunique()) if has_student_id else 0,
            "subject_count": int(df["subject_display"].nunique()),
            "topic_count": int(df["topic_display"].nunique()),
            "weakest_topic": topics[0]["topic"] if topics else "—",
            "weakest_topic_score": topics[0]["avg_score"] if topics else 0.0,
        },
        "subjects": subject_cards,
        "topics": topics,
        "students": students,
        "available_topics": sorted({str(t["topic"]) for t in topics}),
    }


def compute_overall_analysis(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    user: dict[str, Any],
    filters: dict[str, Any] | None = None,
    proficiency_threshold: float = 50.0,
    at_risk_threshold: float = 45.0,
) -> dict[str, Any]:
    """Consolidated Overall Analysis dashboard: avg, weekly student reports, weakest topics,
    early-warning status, data completeness, and interactive performance heatmaps."""
    filters = dict(filters or {})
    catalog = _compute_scope_catalog(conn, dataset["id"], user)
    df = load_filtered_df(
        conn,
        dataset["id"],
        user=user,
        filters=filters,
        respect_teacher_scope=(user.get("role") == "teacher"),
    )
    if df.empty:
        selected_grade = filters.get("grade") or "all"
        selected_section = filters.get("section") or "all"
        avail_names = ", ".join(g["grade"] for g in catalog["available_grades"]) or "none"
        scope_desc = (
            f"{selected_grade} — Section {selected_section}"
            if (selected_grade != "all" and selected_section != "all")
            else (selected_grade if selected_grade != "all" else (f"Section {selected_section}" if selected_section != "all" else "selected filters"))
        )
        return {
            "empty": True,
            "message": (
                f"No assessment records found for {scope_desc}. "
                f"The active dataset currently contains: {avail_names}"
                + (f" (sections: {', '.join(catalog['available_sections'])})" if catalog["available_sections"] else " (no 'section' column populated yet)")
                + ". No data has been fabricated. Select an existing class or upload Class 10 / Section records."
            ),
            "catalog": catalog,
            "filters": filters,
            "dataset": {"id": dataset["id"], "name": dataset["name"], "source_type": dataset["source_type"]},
        }

    schema_flags = dataset["schema_flags"]
    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    has_date = bool(schema_flags.get("has_date") and df["assessment_date"].notna().any())

    # 1. Average student performance KPIs
    avg_score = round(float(df["percentage"].mean()), 1)
    proficiency_rate = round(float((df["percentage"] >= proficiency_threshold).mean() * 100.0), 1)
    mastery_rate = round(float((df["percentage"] >= 75.0).mean() * 100.0), 1)
    unique_students = int(df["student_id"].dropna().nunique()) if has_student_id else 0

    # 2. Weakest topics identification
    weak_topics = []
    for (subj, topic), sub in df.groupby(["subject_display", "topic_display"]):
        t_avg = round(float(sub["percentage"].mean()), 1)
        strug = int((sub["percentage"] < proficiency_threshold).sum())
        strug_pct = round(strug / max(1, len(sub)) * 100.0, 1)
        weak_topics.append({
            "subject": str(subj),
            "topic": str(topic),
            "avg_score": t_avg,
            "struggling_count": strug,
            "struggling_pct": strug_pct,
            "record_count": int(len(sub)),
            "student_count": int(sub["student_id"].dropna().nunique()) if has_student_id else 0,
            "severity": _severity_label(t_avg, strug_pct),
        })
    weak_topics.sort(key=lambda x: (x["avg_score"], -x["struggling_pct"]))

    # 3. Early-warning status for students
    risk_data = compute_risk_profiles(df, schema_flags, at_risk_threshold=at_risk_threshold)

    # 4. Data completeness monitoring (includes Section!)
    completeness = compute_data_completeness(df, schema_flags)

    # 5. Student-wise weekly performance reports (honestly grouped from actual assessment_date)
    weeks: list[dict[str, str]] = []
    weekly_reports: list[dict[str, Any]] = []
    date_cadence = "none"
    cadence_note = "Assessment dates are not present in this dataset, so weekly reports cannot be generated without fabricating dates."
    trend_delta = None

    if has_date:
        ddf = df.dropna(subset=["assessment_date"]).copy()
        ddf["dt"] = pd.to_datetime(ddf["assessment_date"], errors="coerce")
        ddf = ddf.dropna(subset=["dt"])
        if not ddf.empty:
            distinct_dates = sorted(ddf["dt"].dt.normalize().unique())
            if len(distinct_dates) >= 2:
                gaps = [(distinct_dates[i] - distinct_dates[i - 1]).days for i in range(1, len(distinct_dates))]
                median_gap = float(np.median(gaps))
                date_cadence = "weekly" if median_gap <= 10 else "periodic"
            else:
                date_cadence = "single"

            iso = ddf["dt"].dt.isocalendar()
            ddf["week_key"] = iso.year.astype(str) + "-W" + iso.week.astype(str).str.zfill(2)
            week_meta = (
                ddf.groupby("week_key")
                .agg(min_dt=("dt", "min"), period=("period_label", "first"))
                .sort_values("min_dt")
            )
            recent_week_keys = list(week_meta.index[-8:])
            for wk in recent_week_keys:
                row = week_meta.loc[wk]
                weeks.append({
                    "key": str(wk),
                    "label": f"{wk} ({row['min_dt'].strftime('%b %d')})",
                    "assessment": str(row["period"])[:22],
                })

            if date_cadence == "weekly":
                cadence_note = f"Showing the latest {len(weeks)} recorded weekly periods from actual assessment dates."
            elif date_cadence == "periodic":
                cadence_note = (
                    f"Assessments in this dataset are recorded on {len(distinct_dates)} periodic/term dates "
                    f"(not strictly every week). Scores are grouped honestly into their actual calendar weeks below."
                )
            else:
                cadence_note = "Only 1 assessment date is present in the selected records."

            # Overall delta across first vs latest displayed week
            w_means = ddf[ddf["week_key"].isin(recent_week_keys)].groupby("week_key")["percentage"].mean()
            if len(recent_week_keys) >= 2 and recent_week_keys[0] in w_means and recent_week_keys[-1] in w_means:
                trend_delta = round(float(w_means[recent_week_keys[-1]] - w_means[recent_week_keys[0]]), 1)

            if has_student_id:
                risk_lookup = {p["entity_id"]: p["risk_level"] for p in risk_data["profiles"]}
                stu_grp = ddf.groupby(["student_id", "grade_display", "school_display"])
                for (sid, grd, sch), sub in stu_grp:
                    wk_scores = sub.groupby("week_key")["percentage"].mean().round(1).to_dict()
                    series = {wk: (float(wk_scores[wk]) if wk in wk_scores else None) for wk in recent_week_keys}
                    present_vals = [series[wk] for wk in recent_week_keys if series[wk] is not None]
                    w_avg = round(float(np.mean(present_vals)), 1) if present_vals else round(float(sub["percentage"].mean()), 1)
                    delta = round(float(present_vals[-1] - present_vals[0]), 1) if len(present_vals) >= 2 else None
                    weekly_reports.append({
                        "entity_id": str(sid),
                        "grade": str(grd),
                        "school_name": str(sch),
                        "scores_by_week": series,
                        "avg_score": w_avg,
                        "latest_score": present_vals[-1] if present_vals else None,
                        "delta": delta,
                        "assessments": int(len(sub)),
                        "risk_level": risk_lookup.get(str(sid), "On Track"),
                    })
                weekly_reports.sort(key=lambda r: r["avg_score"])
            else:
                # Honest group-level weekly report fallback if Student ID is missing
                for (sch, grd), sub in ddf.groupby(["school_display", "grade_display"]):
                    wk_scores = sub.groupby("week_key")["percentage"].mean().round(1).to_dict()
                    series = {wk: (float(wk_scores[wk]) if wk in wk_scores else None) for wk in recent_week_keys}
                    present_vals = [series[wk] for wk in recent_week_keys if series[wk] is not None]
                    w_avg = round(float(np.mean(present_vals)), 1) if present_vals else round(float(sub["percentage"].mean()), 1)
                    delta = round(float(present_vals[-1] - present_vals[0]), 1) if len(present_vals) >= 2 else None
                    weekly_reports.append({
                        "entity_id": f"{sch} · {grd}",
                        "grade": str(grd),
                        "school_name": str(sch),
                        "scores_by_week": series,
                        "avg_score": w_avg,
                        "latest_score": present_vals[-1] if present_vals else None,
                        "delta": delta,
                        "assessments": int(len(sub)),
                        "risk_level": "High Risk" if w_avg < 45 else ("Watchlist" if w_avg < 58 else "On Track"),
                    })

    # 6. Interactive performance heatmaps (Subject x Topic, Grade x Subject, Students x Topics)
    def build_matrix(row_col: str, col_col: str, max_rows: int = 20, max_cols: int = 12, sort_rows_asc: bool = False) -> dict[str, Any]:
        if df.empty or row_col not in df.columns or col_col not in df.columns:
            return {"rows": [], "columns": []}
        row_order = df.groupby(row_col)["percentage"].mean()
        row_order = row_order.sort_values(ascending=sort_rows_asc).index.tolist()[:max_rows]
        col_order = df.groupby(col_col)["percentage"].mean().sort_values(ascending=True).index.tolist()[:max_cols]
        sub_df = df[df[row_col].isin(row_order) & df[col_col].isin(col_order)]
        grouped = sub_df.groupby([row_col, col_col])["percentage"].agg(["mean", "count"]).reset_index()
        lookup: dict[tuple[str, str], dict[str, Any]] = {}
        for _, gr in grouped.iterrows():
            lookup[(str(gr[row_col]), str(gr[col_col]))] = {
                "value": round(float(gr["mean"]), 1),
                "count": int(gr["count"]),
            }
        rows_out = []
        for rk in row_order:
            cells = []
            for ck in col_order:
                info = lookup.get((str(rk), str(ck)))
                cells.append({
                    "col": str(ck),
                    "value": info["value"] if info else None,
                    "count": info["count"] if info else 0,
                })
            rows_out.append({"row": str(rk), "cells": cells})
        return {"rows": rows_out, "columns": [str(c) for c in col_order]}

    heatmaps = {
        "grade_subject": build_matrix("grade_display", "subject_display", max_rows=12, max_cols=10, sort_rows_asc=False),
        "subject_topic": build_matrix("subject_display", "topic_display", max_rows=12, max_cols=10, sort_rows_asc=True),
        "student_topic": build_matrix("student_id", "topic_display", max_rows=18, max_cols=8, sort_rows_asc=True) if has_student_id else {"rows": [], "columns": []},
    }

    # Weekly/chronological trend line for overall performance
    trend_series = []
    if has_date:
        tdf = df.dropna(subset=["assessment_date"]).groupby("assessment_date").agg(
            label=("period_label", "first"),
            avg_score=("percentage", "mean"),
            proficiency_rate=("percentage", lambda s: (s >= proficiency_threshold).mean() * 100.0),
        ).sort_index()
        for dt_key, tr in tdf.iterrows():
            trend_series.append({
                "date": str(dt_key)[:10],
                "label": str(tr["label"])[:18],
                "avg_score": round(float(tr["avg_score"]), 1),
                "proficiency_rate": round(float(tr["proficiency_rate"]), 1),
            })

    return {
        "empty": False,
        "dataset": {
            "id": dataset["id"],
            "name": dataset["name"],
            "source_type": dataset["source_type"],
            "quality_score": dataset["quality_score"],
        },
        "catalog": catalog,
        "filters": filters,
        "schema_flags": schema_flags,
        "kpis": {
            "avg_score": avg_score,
            "proficiency_rate": proficiency_rate,
            "mastery_rate": mastery_rate,
            "total_records": int(len(df)),
            "unique_students": unique_students,
            "entity_mode": risk_data["entity_mode"],
            "high_risk_count": risk_data["counts"]["high_risk"],
            "watchlist_count": risk_data["counts"]["watchlist"],
            "on_track_count": risk_data["counts"]["on_track"],
            "total_entities": risk_data["counts"]["total"],
            "weakest_topic": weak_topics[0]["topic"] if weak_topics else "—",
            "weakest_subject": weak_topics[0]["subject"] if weak_topics else "—",
            "weakest_topic_score": weak_topics[0]["avg_score"] if weak_topics else 0.0,
            "trend_delta": trend_delta,
            "completeness_pct": completeness["overall_pct"],
        },
        "trend_series": trend_series,
        "weekly": {
            "cadence": date_cadence,
            "note": cadence_note,
            "weeks": weeks,
            "reports": weekly_reports[:100],
            "total_entities": len(weekly_reports),
            "entity_mode": "student" if has_student_id else "group",
        },
        "weak_topics": weak_topics[:15],
        "early_warnings": {
            "counts": risk_data["counts"],
            "profiles": risk_data["profiles"][:30],
        },
        "data_completeness": completeness,
        "heatmaps": heatmaps,
        "available_topics": sorted({str(t["topic"]) for t in weak_topics}),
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
