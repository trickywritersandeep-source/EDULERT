"""Demo dataset generator and sample CSV template for EDULERT.

Creates a realistic 3-year historical assessment dataset (2024-25, 2025-26, 2026-27)
across multiple regions, schools, grades, subjects, and topics.
Explicitly marked with source_type='demo'. Never invents attendance data.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sqlite3
from typing import Any

import numpy as np

from .database import hash_password, utc_now

SCHOOLS: list[dict[str, str]] = [
    {"school_id": "SCH-101", "school_name": "Maplewood Public School", "region": "North Valley"},
    {"school_id": "SCH-102", "school_name": "Oakridge Middle School", "region": "North Valley"},
    {"school_id": "SCH-103", "school_name": "Cedar Hills School", "region": "East Ridge"},
    {"school_id": "SCH-104", "school_name": "Riverbend High School", "region": "East Ridge"},
    {"school_id": "SCH-105", "school_name": "Suncrest Academy", "region": "South Metro"},
    {"school_id": "SCH-106", "school_name": "Greenfield Central", "region": "South Metro"},
]

SCHOOL_MAP = {s["school_id"]: s for s in SCHOOLS}

GRADES = ["Grade 6", "Grade 7", "Grade 8", "Grade 9"]

SUBJECT_TOPICS: dict[str, list[str]] = {
    "Mathematics": [
        "Fractions & Decimals",
        "Linear Equations",
        "Geometry & Angles",
        "Data Interpretation",
    ],
    "Science": [
        "Force & Motion",
        "Chemical Reactions",
        "Cell Biology",
        "Electricity & Circuits",
    ],
    "English": [
        "Reading Comprehension",
        "Grammar & Syntax",
        "Essay Structure",
        "Vocabulary Usage",
    ],
    "Social Studies": [
        "Civic Institutions",
        "Historical Analysis",
        "Maps & Geography",
        "Economic Basics",
    ],
    "Computer Science": [
        "Algorithms & Loops",
        "Logical Reasoning",
        "Digital Citizenship",
        "Spreadsheets & Data",
    ],
}

# 3 years × 3 terms = 9 chronological assessment periods
ASSESSMENT_SCHEDULE = [
    ("2024-25 Term 1", "2024-07-18", "2024-25", 0),
    ("2024-25 Term 2", "2024-11-12", "2024-25", 1),
    ("2024-25 Term 3", "2025-03-14", "2024-25", 2),
    ("2025-26 Term 1", "2025-07-21", "2025-26", 3),
    ("2025-26 Term 2", "2025-11-14", "2025-26", 4),
    ("2025-26 Term 3", "2026-03-16", "2025-26", 5),
    ("2026-27 Term 1", "2026-07-20", "2026-27", 6),
    ("2026-27 Term 2", "2026-10-18", "2026-27", 7),
    ("2026-27 Diagnostic", "2026-12-04", "2026-27", 8),
]

# Intentional class-wide systemic challenges so Admin Faculty Training detector shows clear signal
SYSTEMIC_GAPS: dict[tuple[str, str, str, str], float] = {
    ("SCH-102", "Grade 7", "Mathematics", "Linear Equations"): -27.0,
    ("SCH-102", "Grade 7", "Mathematics", "Data Interpretation"): -14.0,
    ("SCH-104", "Grade 8", "Science", "Chemical Reactions"): -25.0,
    ("SCH-104", "Grade 8", "Science", "Electricity & Circuits"): -13.0,
    ("SCH-105", "Grade 6", "English", "Essay Structure"): -23.0,
    ("SCH-101", "Grade 9", "Computer Science", "Algorithms & Loops"): -22.0,
    ("SCH-106", "Grade 8", "Mathematics", "Geometry & Angles"): -18.0,
}

REGION_OFFSET = {
    "North Valley": 2.0,
    "East Ridge": -1.5,
    "South Metro": 0.5,
}

SCHOOL_OFFSET = {
    "SCH-101": 4.0,
    "SCH-102": -2.5,
    "SCH-103": 2.5,
    "SCH-104": -3.0,
    "SCH-105": -1.5,
    "SCH-106": 2.0,
}


def ensure_demo_student(conn: sqlite3.Connection) -> None:
    """Idempotently ensure the demo Student Portal account and teacher Class 10 scope exist."""
    # Ensure teacher@edulert.demo can view Class 10 + Computer Science in demo mode
    t_row = conn.execute(
        "SELECT id, grades_json, subjects_json FROM users WHERE LOWER(email) = ?",
        ("teacher@edulert.demo",),
    ).fetchone()
    if t_row:
        grades = json.loads(t_row["grades_json"] or "[]")
        subjects = json.loads(t_row["subjects_json"] or "[]")
        changed = False
        if "Class 10" not in grades:
            grades.append("Class 10")
            changed = True
        if "Computer Science" not in subjects:
            subjects.append("Computer Science")
            changed = True
        if changed:
            conn.execute(
                "UPDATE users SET grades_json = ?, subjects_json = ? WHERE id = ?",
                (json.dumps(grades), json.dumps(subjects), t_row["id"]),
            )

    row = conn.execute(
        "SELECT id FROM users WHERE LOWER(email) = ?",
        ("student@edulert.demo",),
    ).fetchone()
    if row:
        return
    conn.execute(
        """
        INSERT INTO users (name, email, password_hash, role, title, school_ids_json, grades_json, subjects_json, region, student_id, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "Aarav Patel (STU-0033)",
            "student@edulert.demo",
            hash_password("edulert123"),
            "student",
            "Grade 6 Student · Oakridge Middle School",
            json.dumps(["SCH-102"]),
            json.dumps(["Grade 6"]),
            json.dumps([]),
            "North Valley",
            "STU-0033",
            1,
            utc_now(),
        ),
    )


def seed_demo_users(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count > 0:
        ensure_demo_student(conn)
        return

    now = utc_now()
    demo_users = [
        (
            "Ms. Priya Sharma",
            "teacher@edulert.demo",
            hash_password("edulert123"),
            "teacher",
            "Senior Subject Teacher — Math & Science",
            json.dumps(["SCH-101", "SCH-102"]),
            json.dumps(["Grade 6", "Grade 7"]),
            json.dumps(["Mathematics", "Science", "English"]),
            "North Valley",
            1,
            now,
        ),
        (
            "Mr. David Chen",
            "david.chen@edulert.demo",
            hash_password("edulert123"),
            "teacher",
            "STEM Faculty Lead",
            json.dumps(["SCH-103", "SCH-104"]),
            json.dumps(["Grade 8", "Grade 9"]),
            json.dumps(["Science", "Computer Science", "Mathematics"]),
            "East Ridge",
            1,
            now,
        ),
        (
            "Dr. Ananya Rao",
            "admin@edulert.demo",
            hash_password("edulert123"),
            "admin",
            "District Education Officer",
            json.dumps([]),
            json.dumps([]),
            json.dumps([]),
            "All Regions",
            1,
            now,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO users (name, email, password_hash, role, title, school_ids_json, grades_json, subjects_json, region, student_id, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [(*u[:9], "", *u[9:]) for u in demo_users],
    )
    ensure_demo_student(conn)


def ensure_class10_demo_data(conn: sqlite3.Connection) -> None:
    """Idempotently enrich the built-in DEMO dataset with Class 10 (10-A..10-D),
    8 consecutive weekly assessments, PPT-aligned Math topics (Differentiation,
    Integration, Matrices, Vectors), section labels on existing grades, and
    matching Class 10 interventions / remarks / faculty training alert.

    All rows remain inside the dataset with source_type='demo' (DEMO DATA badge).
    """
    ds_row = conn.execute(
        "SELECT id, schema_flags_json, column_mapping_json FROM datasets WHERE source_type = 'demo' ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if not ds_row:
        return
    dataset_id = int(ds_row["id"])
    now = utc_now()

    # 1. Backfill clean section codes on existing Grade 6-9 demo rows missing section
    null_sec = conn.execute(
        "SELECT COUNT(*) FROM assessments WHERE dataset_id = ? AND grade != 'Class 10' AND (section IS NULL OR section = '')",
        (dataset_id,),
    ).fetchone()[0]
    if null_sec > 0:
        conn.execute(
            """
            UPDATE assessments
            SET section = CASE
                WHEN grade = 'Grade 6' THEN CASE WHEN (CAST(SUBSTR(COALESCE(student_id,'0'), 5) AS INTEGER) % 2) = 0 THEN '6-B' ELSE '6-A' END
                WHEN grade = 'Grade 7' THEN CASE WHEN (CAST(SUBSTR(COALESCE(student_id,'0'), 5) AS INTEGER) % 2) = 0 THEN '7-B' ELSE '7-A' END
                WHEN grade = 'Grade 8' THEN CASE WHEN (CAST(SUBSTR(COALESCE(student_id,'0'), 5) AS INTEGER) % 2) = 0 THEN '8-B' ELSE '8-A' END
                WHEN grade = 'Grade 9' THEN CASE WHEN (CAST(SUBSTR(COALESCE(student_id,'0'), 5) AS INTEGER) % 2) = 0 THEN '9-B' ELSE '9-A' END
                ELSE 'A'
            END
            WHERE dataset_id = ? AND grade != 'Class 10' AND (section IS NULL OR section = '')
            """,
            (dataset_id,),
        )

    # 2. Seed Class 10 (10-A, 10-B, 10-C, 10-D) if absent
    c10_exists = conn.execute(
        "SELECT COUNT(*) FROM assessments WHERE dataset_id = ? AND grade = 'Class 10'",
        (dataset_id,),
    ).fetchone()[0]
    if c10_exists == 0:
        rng = np.random.default_rng(2026)
        weeks = [
            ("Week 1 Quiz", "2026-10-30", "2026-27", 0),
            ("Week 2 Quiz", "2026-11-06", "2026-27", 1),
            ("Week 3 Check", "2026-11-13", "2026-27", 2),
            ("Week 4 Quiz", "2026-11-20", "2026-27", 3),
            ("Week 5 Test", "2026-11-27", "2026-27", 4),
            ("Week 6 Check", "2026-12-04", "2026-27", 5),
            ("Week 7 Quiz", "2026-12-11", "2026-27", 6),
            ("Week 8 Review", "2026-12-18", "2026-27", 7),
        ]
        c10_subjects: dict[str, list[str]] = {
            "Mathematics": ["Differentiation", "Integration", "Matrices", "Vectors"],
            "Science": ["Chemical Reactions", "Electricity & Circuits", "Force & Motion", "Cell Biology"],
            "English": ["Reading Comprehension", "Grammar & Syntax", "Essay Structure", "Vocabulary Usage"],
            "Computer Science": ["Algorithms & Loops", "Logical Reasoning", "Spreadsheets & Data", "Digital Citizenship"],
        }
        section_profiles = {
            "10-A": {"base": 71.0, "slope": 1.0, "school_id": "SCH-101", "school_name": "Maplewood Public School", "region": "North Valley"},
            "10-B": {"base": 52.0, "slope": -1.4, "school_id": "SCH-101", "school_name": "Maplewood Public School", "region": "North Valley"},
            "10-C": {"base": 64.0, "slope": 0.4, "school_id": "SCH-101", "school_name": "Maplewood Public School", "region": "North Valley"},
            "10-D": {"base": 79.0, "slope": 1.3, "school_id": "SCH-101", "school_name": "Maplewood Public School", "region": "North Valley"},
        }
        # Deliberate topic gaps matching Slide 5 storytelling
        topic_offsets: dict[tuple[str, str, str], float] = {
            ("10-B", "Mathematics", "Differentiation"): -22.0,
            ("10-B", "Mathematics", "Integration"): -12.0,
            ("10-B", "Science", "Chemical Reactions"): -18.0,
            ("10-A", "Mathematics", "Integration"): -11.0,
            ("10-A", "Mathematics", "Differentiation"): -6.0,
            ("10-C", "Science", "Electricity & Circuits"): -13.0,
            ("10-C", "English", "Essay Structure"): -10.0,
            ("10-D", "Computer Science", "Algorithms & Loops"): -7.0,
        }
        genders = ["Female", "Male", "Non-Binary"]
        gender_weights = [0.49, 0.47, 0.04]
        rows_to_insert: list[tuple[Any, ...]] = []

        for sec, prof in section_profiles.items():
            for idx in range(1, 13):
                stu_id = f"STU-{sec.replace('-', '')}-{idx:02d}"
                gender = str(rng.choice(genders, p=gender_weights))
                # Create clear individual spread: some struggling, some improving, some strong
                ability = float(rng.normal(0.0, 9.5))
                if idx <= 3 and sec == "10-B":
                    ability -= 11.0
                elif idx >= 10:
                    ability += 8.0
                stu_slope = prof["slope"] + float(rng.normal(0.0, 0.9))
                if idx in (2, 5) and sec == "10-B":
                    stu_slope = -2.4  # clearly declining early-warning examples
                elif idx in (1, 4) and sec == "10-A":
                    stu_slope = 2.1   # improving examples

                for subj, topic_list in c10_subjects.items():
                    subj_off = float(rng.normal(0.0, 4.0))
                    for wk_name, wk_date, acad_yr, w_idx in weeks:
                        # Rotate across all 4 topics cleanly (each topic tested twice across 8 weeks)
                        topic = topic_list[w_idx % len(topic_list)]
                        t_off = topic_offsets.get((sec, subj, topic), 0.0)
                        noise = float(rng.normal(0.0, 4.2))
                        pct = round(max(14.0, min(98.0, prof["base"] + ability + subj_off + t_off + stu_slope * w_idx + noise)), 1)
                        max_marks = 50.0
                        marks_obt = round((pct / 100.0) * max_marks, 1)
                        row_hash = hashlib.md5(
                            f"{stu_id}|Class 10|{sec}|{prof['school_id']}|{subj}|{topic}|{wk_name}|{wk_date}|{marks_obt}".encode()
                        ).hexdigest()
                        rows_to_insert.append((
                            dataset_id, stu_id, "Class 10", sec,
                            prof["school_id"], prof["school_name"], prof["region"],
                            subj, topic, wk_name, wk_date, acad_yr,
                            marks_obt, max_marks, pct, gender, row_hash,
                        ))

        conn.executemany(
            """
            INSERT INTO assessments (
                dataset_id, student_id, grade, section, school_id, school_name, region,
                subject, topic, assessment_name, assessment_date, academic_year,
                marks_obtained, max_marks, percentage, gender, row_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows_to_insert,
        )

        # Seed Class 10 interventions (completed before/after + active + planned)
        c10_interventions = [
            ("student", "STU-10B-01", "STU-10B-01", "Class 10", "SCH-101", "North Valley", "Mathematics", "Differentiation", "Chain Rule Step-by-Step Clinic", "Small-Group Coaching", "completed", 32.0, 56.0, "2026-12-18", "Week 8 Review", "Observed +24 pt lift after worked-example coaching."),
            ("student", "STU-10B-02", "STU-10B-02", "Class 10", "SCH-101", "North Valley", "Mathematics", "Differentiation", "Solved Derivative Practice Pack", "Targeted Tutoring", "in_progress", 28.0, None, None, None, "Scheduled for 3 guided sessions before unit exam."),
            ("class", "Class 10 · 10-B Group", None, "Class 10", "SCH-101", "North Valley", "Science", "Chemical Reactions", "Balancing Equations Lab Reset", "Guided Re-teaching", "completed", 41.5, 62.0, "2026-12-11", "Week 7 Quiz", "Color-coded atom-counting cards improved group scores."),
            ("student", "STU-10A-03", "STU-10A-03", "Class 10", "SCH-101", "North Valley", "Mathematics", "Integration", "Integration Substitution Drill", "Practice Sheet", "planned", 49.0, None, None, None, "Targeted practice assigned for next week."),
        ]
        for row in c10_interventions:
            conn.execute(
                """
                INSERT INTO interventions (
                    dataset_id, target_type, target_label, student_id, grade, school_id, region,
                    subject, topic, activity_title, strategy_type, description,
                    assigned_by, assigned_email, status, baseline_score, followup_score,
                    followup_date, followup_assessment_name, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Ms. Priya Sharma', 'teacher@edulert.demo', ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (dataset_id, *row[:10], f"Class 10 support plan for {row[7]}.", *row[10:], now, now),
            )

        # Seed Class 10 teacher remarks
        c10_remarks = [
            ("STU-10B-01", "Class 10", "SCH-101", "Mathematics", "Differentiation", "STU-10B-01", "Improvement", "Responded well to step-by-step Chain Rule breakdown; now checking inner derivatives consistently."),
            ("STU-10B-02", "Class 10", "SCH-101", "Mathematics", "Differentiation", "STU-10B-02", "Early Concern", "Frequent sign errors in composite functions. Recommended 1:1 worked example review."),
            ("STU-10A-03", "Class 10", "SCH-101", "Mathematics", "Integration", "STU-10A-03", "Observation", "Solid on basic integrals; hesitates when picking substitution variables."),
        ]
        for r in c10_remarks:
            conn.execute(
                """
                INSERT INTO teacher_remarks (
                    dataset_id, student_id, grade, school_id, subject, topic,
                    target_label, author_name, author_email, tag, remark, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Ms. Priya Sharma', 'teacher@edulert.demo', ?, ?, ?)
                """,
                (dataset_id, *r, now),
            )

        # Seed Class 10-B systemic Faculty Training recommendation
        conn.execute(
            """
            INSERT INTO faculty_training (
                dataset_id, school_id, school_name, region, grade, subject, topic,
                struggling_pct, learner_count, avg_score, recommended_module,
                priority, status, scheduled_date, facilitator, notes, created_at, updated_at
            ) VALUES (?, 'SCH-101', 'Maplewood Public School', 'North Valley', 'Class 10', 'Mathematics', 'Differentiation', 75.0, 12, 34.5, 'Calculus Concept Sequencing & Chain Rule Workshop (2 hrs)', 'Critical', 'recommended', NULL, 'Senior Math Pedagogy Lead', 'Class 10-B shows systemic difficulty with Differentiation (Chain Rule). Demo support recommendation.', ?, ?)
            """,
            (dataset_id, now, now),
        )

    # 3. Sync dataset row_count, schema_flags (has_section=True), and column_mapping
    total_rows = conn.execute("SELECT COUNT(*) FROM assessments WHERE dataset_id = ?", (dataset_id,)).fetchone()[0]
    flags = json.loads(ds_row["schema_flags_json"] or "{}")
    flags["has_section"] = True
    mapping = json.loads(ds_row["column_mapping_json"] or "{}")
    mapping["section"] = "section"
    conn.execute(
        "UPDATE datasets SET row_count = ?, schema_flags_json = ?, column_mapping_json = ? WHERE id = ?",
        (total_rows, json.dumps(flags), json.dumps(mapping), dataset_id),
    )


def seed_demo_dataset(conn: sqlite3.Connection) -> int:
    existing = conn.execute(
        "SELECT id FROM datasets WHERE source_type = 'demo' LIMIT 1"
    ).fetchone()
    if existing:
        ensure_class10_demo_data(conn)
        return int(existing[0])

    rng = np.random.default_rng(42)
    now = utc_now()

    schema_flags = {
        "has_student_id": True,
        "has_grade": True,
        "has_school_id": True,
        "has_region": True,
        "has_subject": True,
        "has_topic": True,
        "has_assessment_name": True,
        "has_date": True,
        "has_gender": True,
        "has_attendance": False,
    }

    column_mapping = {
        "student_id": "student_id",
        "grade": "grade",
        "school_id": "school_id",
        "school_name": "school_name",
        "region": "region",
        "subject": "subject",
        "topic": "topic",
        "assessment_name": "assessment_name",
        "assessment_date": "assessment_date",
        "marks_obtained": "marks_obtained",
        "max_marks": "max_marks",
        "gender": "gender",
    }

    # Build 192 students across 6 schools × 4 grades = 24 classes × 8 students each
    # Compact yet statistically rich (192 × 5 subjects × 9 terms = 8,640 rows — super fast!)
    records: list[tuple[Any, ...]] = []
    student_profiles: list[dict[str, Any]] = []
    student_counter = 1

    subjects = list(SUBJECT_TOPICS.keys())
    genders = ["Female", "Male", "Non-Binary"]
    gender_probs = [0.49, 0.48, 0.03]

    # Pick a few exemplary students to attach seeded teacher remarks and interventions
    for school in SCHOOLS:
        sid = school["school_id"]
        sname = school["school_name"]
        region = school["region"]
        for grade in GRADES:
            for idx in range(8):
                student_id = f"STU-{student_counter:04d}"
                student_counter += 1
                gender = str(rng.choice(genders, p=gender_probs))

                # Assign realistic learner trajectory archetype
                roll = rng.random()
                if roll < 0.30:
                    archetype = "strong"
                    base = rng.uniform(76, 91)
                    slope = rng.uniform(-0.3, 1.0)
                elif roll < 0.62:
                    archetype = "steady"
                    base = rng.uniform(57, 74)
                    slope = rng.uniform(-0.6, 0.9)
                elif roll < 0.80:
                    archetype = "declining"
                    base = rng.uniform(62, 76)
                    slope = rng.uniform(-3.6, -1.9)
                elif roll < 0.91:
                    archetype = "improving"
                    base = rng.uniform(42, 55)
                    slope = rng.uniform(1.8, 3.2)
                else:
                    archetype = "chronically_low"
                    base = rng.uniform(34, 49)
                    slope = rng.uniform(-1.3, 0.4)

                # Personal subject affinity
                subj_affinity = {s: float(rng.normal(0, 6.5)) for s in subjects}

                student_profiles.append(
                    {
                        "student_id": student_id,
                        "school_id": sid,
                        "school_name": sname,
                        "region": region,
                        "grade": grade,
                        "gender": gender,
                        "archetype": archetype,
                        "base": base,
                        "slope": slope,
                    }
                )

                for subj in subjects:
                    topics = SUBJECT_TOPICS[subj]
                    for assess_name, assess_date, acad_year, t_idx in ASSESSMENT_SCHEDULE:
                        # Rotate topics smoothly so each topic gets assessed 2–3 times across 3 years
                        topic = topics[(t_idx + subjects.index(subj)) % len(topics)]
                        max_marks = 100.0 if t_idx % 3 == 2 else 50.0

                        # Compute expected score %
                        sys_penalty = SYSTEMIC_GAPS.get((sid, grade, subj, topic), 0.0)
                        if sys_penalty < 0:
                            # Systemic gap gradually worsens in years 2-3 to demonstrate early warning
                            sys_effect = sys_penalty * (0.55 + 0.09 * t_idx)
                        else:
                            sys_effect = 0.0

                        # Extra volatility on late terms for declining students
                        noise = float(rng.normal(0, 4.8))
                        score_pct = (
                            base
                            + REGION_OFFSET[region]
                            + SCHOOL_OFFSET[sid]
                            + subj_affinity[subj]
                            + slope * t_idx
                            + sys_effect
                            + noise
                        )

                        # Clamp realistically
                        score_pct = float(np.clip(score_pct, 12.0, 99.0))
                        marks_obtained = round((score_pct / 100.0) * max_marks, 1)
                        actual_pct = round((marks_obtained / max_marks) * 100.0, 1)

                        row_hash = hashlib.md5(
                            f"{student_id}|{subj}|{topic}|{assess_name}|{assess_date}|{marks_obtained}".encode()
                        ).hexdigest()

                        records.append(
                            (
                                None,  # dataset_id placeholder
                                student_id,
                                grade,
                                sid,
                                sname,
                                region,
                                subj,
                                topic,
                                assess_name,
                                assess_date,
                                acad_year,
                                marks_obtained,
                                max_marks,
                                actual_pct,
                                gender,
                                row_hash,
                            )
                        )

    cursor = conn.execute(
        """
        INSERT INTO datasets (
            name, description, source_type, file_name, uploaded_by, uploaded_at,
            row_count, skipped_rows, duplicate_count, quality_score,
            warnings_json, missing_summary_json, column_mapping_json, schema_flags_json, is_active
        ) VALUES (?, ?, 'demo', ?, ?, ?, ?, 0, 0, 98.5, ?, ?, ?, ?, 1)
        """,
        (
            "3-Year District Demo Dataset (2024–2027)",
            "Synthetic demonstration data covering 6 schools, 3 regions, Grades 6–9, 5 subjects, and 192 anonymised learners over 3 academic years. Attendance data is intentionally excluded because it is not present in the source file.",
            "edulert_demo_3yr_assessments.csv",
            "System Seed",
            now,
            len(records),
            json.dumps(
                [
                    "This is demonstration data generated for testing and judging. Upload your own CSV or Excel file in Dataset Management to analyse real records.",
                    "Optional field 'attendance' is not present in this dataset and is never fabricated.",
                ]
            ),
            json.dumps({}),
            json.dumps(column_mapping),
            json.dumps(schema_flags),
        ),
    )
    dataset_id = int(cursor.lastrowid)

    # Inject dataset_id and bulk insert
    full_records = [(dataset_id, *r[1:]) for r in records]
    conn.executemany(
        """
        INSERT INTO assessments (
            dataset_id, student_id, grade, school_id, school_name, region,
            subject, topic, assessment_name, assessment_date, academic_year,
            marks_obtained, max_marks, percentage, gender, row_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        full_records,
    )

    # Seed realistic teacher remarks & interventions linked to real students from the demo data
    declining_students = [
        p for p in student_profiles if p["school_id"] in ("SCH-101", "SCH-102") and p["grade"] in ("Grade 6", "Grade 7") and p["archetype"] in ("declining", "chronically_low")
    ][:6]
    other_struggling = [
        p for p in student_profiles if p["school_id"] in ("SCH-103", "SCH-104", "SCH-105") and p["archetype"] in ("declining", "chronically_low")
    ][:6]

    remark_seeds = [
        (declining_students[0], "Mathematics", "Linear Equations", "Needs Support", "Consistent difficulty isolating variables in two-step equations; responded well when shown visual balance models."),
        (declining_students[1], "Science", "Force & Motion", "Progress Check", "Understands definitions verbally but struggles with applying formulas in word problems."),
        (declining_students[2], "English", "Reading Comprehension", "Family Follow-up", "Shared weekly reading checklist with guardian; student showed stronger focus during group discussion."),
    ] if len(declining_students) >= 3 else []

    for stu, subj, topic, tag, text in remark_seeds:
        conn.execute(
            """
            INSERT INTO teacher_remarks (
                dataset_id, student_id, grade, school_id, subject, topic,
                target_label, author_name, author_email, tag, remark, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_id,
                stu["student_id"],
                stu["grade"],
                stu["school_id"],
                subj,
                topic,
                f"{stu['student_id']} ({stu['grade']})",
                "Ms. Priya Sharma",
                "teacher@edulert.demo",
                tag,
                text,
                now,
            ),
        )

    intervention_seeds = []
    if len(declining_students) >= 5:
        intervention_seeds.extend([
            ("student", f"{declining_students[0]['student_id']} — {declining_students[0]['grade']}", declining_students[0], "Mathematics", "Linear Equations", "Visual Algebra Balance Workshop", "Small-Group Remedial", "completed", 38.0, 56.5, "2026-11-28", "Follow-up Quiz 2", "Student gained confidence solving one- and two-step equations after 3 guided sessions."),
            ("student", f"{declining_students[1]['student_id']} — {declining_students[1]['grade']}", declining_students[1], "Science", "Force & Motion", "Hands-On Lab Concept Bridge", "Targeted Tutoring", "completed", 41.5, 58.0, "2026-12-01", "Lab Mastery Check", "Pairing visual demonstrations with structured formula sheets improved accuracy."),
            ("student", f"{declining_students[2]['student_id']} — {declining_students[2]['grade']}", declining_students[2], "English", "Reading Comprehension", "Guided Annotation & Summary Practice", "Scaffolded Practice", "in_progress", 44.0, None, None, None, "Meeting twice weekly for 20 minutes during resource period."),
            ("class", "Grade 7 — SCH-102 (Mathematics)", declining_students[3], "Mathematics", "Linear Equations", "Co-Taught Concept Reteach Series", "Class-Wide Reteach", "in_progress", 39.2, None, None, None, "Triggered by systemic class-wide alert; using visual step cards."),
            ("student", f"{declining_students[4]['student_id']} — {declining_students[4]['grade']}", declining_students[4], "Mathematics", "Fractions & Decimals", "Peer Tutoring & Number Line Drills", "Peer Mentoring", "planned", 46.0, None, None, None, "Scheduled to start next week with high-performing study partner."),
        ])
    if len(other_struggling) >= 4:
        intervention_seeds.extend([
            ("student", f"{other_struggling[0]['student_id']} — {other_struggling[0]['grade']}", other_struggling[0], "Science", "Chemical Reactions", "Equation Balancing Clinic", "Targeted Tutoring", "completed", 36.0, 54.0, "2026-11-30", "Unit Check-in", "Strong recovery once visual molecule cards were introduced."),
            ("student", f"{other_struggling[1]['student_id']} — {other_struggling[1]['grade']}", other_struggling[1], "Computer Science", "Algorithms & Loops", "Flowchart-First Coding Walkthrough", "Scaffolded Practice", "completed", 43.0, 63.5, "2026-12-02", "Logic Post-Test", "Biggest improvement observed after stepping through loops on paper first."),
            ("student", f"{other_struggling[2]['student_id']} — {other_struggling[2]['grade']}", other_struggling[2], "English", "Essay Structure", "Paragraph Blueprint Graphic Organizer", "Small-Group Remedial", "completed", 40.0, 55.0, "2026-12-03", "Draft Revision 2", "Structured thesis + evidence templates improved clarity."),
            ("class", "Grade 8 — SCH-104 (Science)", other_struggling[3], "Science", "Chemical Reactions", "Diagnostic Lab & Misconception Reset", "Class-Wide Reteach", "planned", 41.0, None, None, None, "Planned alongside faculty refresher workshop."),
        ])

    for ttype, tlabel, stu, subj, topic, title, stype, status, base_s, fol_s, fol_d, fol_n, notes in intervention_seeds:
        conn.execute(
            """
            INSERT INTO interventions (
                dataset_id, target_type, target_label, student_id, grade, school_id, region,
                subject, topic, activity_title, strategy_type, description,
                assigned_by, assigned_email, status, baseline_score, followup_score,
                followup_date, followup_assessment_name, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_id,
                ttype,
                tlabel,
                stu["student_id"] if ttype == "student" else None,
                stu["grade"],
                stu["school_id"],
                stu["region"],
                subj,
                topic,
                title,
                stype,
                f"Structured intervention targeting {topic} in {subj}.",
                "Ms. Priya Sharma" if stu["school_id"] in ("SCH-101", "SCH-102") else "Mr. David Chen",
                "teacher@edulert.demo" if stu["school_id"] in ("SCH-101", "SCH-102") else "david.chen@edulert.demo",
                status,
                base_s,
                fol_s,
                fol_d,
                fol_n,
                notes,
                now,
                now,
            ),
        )

    # Seed one scheduled faculty training plan
    conn.execute(
        """
        INSERT INTO faculty_training (
            dataset_id, school_id, school_name, region, grade, subject, topic,
            struggling_pct, learner_count, avg_score, recommended_module,
            priority, status, scheduled_date, facilitator, notes, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            dataset_id,
            "SCH-102",
            "Oakridge Middle School",
            "North Valley",
            "Grade 7",
            "Mathematics",
            "Linear Equations",
            68.8,
            8,
            41.2,
            "Visual Algebra & Error-Analysis Pedagogy Workshop (3 hrs)",
            "Critical",
            "scheduled",
            "2027-01-12",
            "District Math Mentor Team",
            "Co-planning session focused on diagnosing variable isolation misconceptions early.",
            now,
            now,
        ),
    )

    ensure_class10_demo_data(conn)
    return dataset_id


def generate_sample_csv_template() -> str:
    """Return a clean downloadable CSV template with standard & optional columns."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "student_id",
            "grade",
            "section",
            "school_id",
            "region",
            "subject",
            "topic",
            "assessment_name",
            "assessment_date",
            "marks_obtained",
            "max_marks",
            "gender",
        ]
    )
    sample_rows = [
        ["STU-10A-01", "Class 10", "10-A", "SCH-101", "North Valley", "Mathematics", "Differentiation", "Week 1 Quiz", "2026-10-30", "38", "50", "Female"],
        ["STU-10A-01", "Class 10", "10-A", "SCH-101", "North Valley", "Mathematics", "Integration", "Week 2 Quiz", "2026-11-06", "29", "50", "Female"],
        ["STU-10B-01", "Class 10", "10-B", "SCH-101", "North Valley", "Mathematics", "Differentiation", "Week 1 Quiz", "2026-10-30", "21", "50", "Male"],
        ["STU-10B-02", "Class 10", "10-B", "SCH-101", "North Valley", "Science", "Chemical Reactions", "Week 2 Quiz", "2026-11-06", "24", "50", "Female"],
        ["STU-10C-01", "Class 10", "10-C", "SCH-101", "North Valley", "Science", "Electricity & Circuits", "Week 1 Quiz", "2026-10-30", "32", "50", "Male"],
        ["STU-10D-01", "Class 10", "10-D", "SCH-101", "North Valley", "Computer Science", "Algorithms & Loops", "Week 1 Quiz", "2026-10-30", "41", "50", ""],
    ]
    writer.writerows(sample_rows)
    return output.getvalue()
