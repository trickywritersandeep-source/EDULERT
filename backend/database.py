"""SQLite database management for EDULERT."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("EDULERT_DB_PATH", str(BASE_DIR / "edulert.db")))


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password: str, salt: str | None = None) -> str:
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    if "$" not in stored_hash:
        return False
    salt, expected = stored_hash.split("$", 1)
    candidate = hash_password(password, salt).split("$", 1)[1]
    return hmac.compare_digest(candidate, expected)


def create_connection() -> sqlite3.Connection:
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        target_path = DB_PATH
    except OSError:
        target_path = BASE_DIR / "edulert.db"
        target_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target_path), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    conn = create_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('teacher', 'admin', 'student')),
                title TEXT DEFAULT '',
                school_ids_json TEXT DEFAULT '[]',
                grades_json TEXT DEFAULT '[]',
                subjects_json TEXT DEFAULT '[]',
                region TEXT DEFAULT '',
                student_id TEXT DEFAULT '',
                is_demo INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS datasets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                source_type TEXT NOT NULL CHECK(source_type IN ('demo', 'uploaded')),
                file_name TEXT DEFAULT '',
                uploaded_by TEXT DEFAULT '',
                uploaded_at TEXT NOT NULL,
                row_count INTEGER DEFAULT 0,
                skipped_rows INTEGER DEFAULT 0,
                duplicate_count INTEGER DEFAULT 0,
                quality_score REAL DEFAULT 100.0,
                warnings_json TEXT DEFAULT '[]',
                missing_summary_json TEXT DEFAULT '{}',
                column_mapping_json TEXT DEFAULT '{}',
                schema_flags_json TEXT DEFAULT '{}',
                is_active INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS assessments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                student_id TEXT,
                grade TEXT,
                section TEXT,
                school_id TEXT,
                school_name TEXT,
                region TEXT,
                subject TEXT,
                topic TEXT,
                assessment_name TEXT,
                assessment_date TEXT,
                academic_year TEXT,
                marks_obtained REAL NOT NULL,
                max_marks REAL NOT NULL,
                percentage REAL NOT NULL,
                gender TEXT,
                row_hash TEXT,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_assess_ds ON assessments(dataset_id);
            CREATE INDEX IF NOT EXISTS idx_assess_student ON assessments(dataset_id, student_id);
            CREATE INDEX IF NOT EXISTS idx_assess_scope ON assessments(dataset_id, region, school_id, grade, subject);
            CREATE INDEX IF NOT EXISTS idx_assess_topic ON assessments(dataset_id, subject, topic);
            CREATE INDEX IF NOT EXISTS idx_assess_date ON assessments(dataset_id, assessment_date);

            CREATE TABLE IF NOT EXISTS teacher_remarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                student_id TEXT,
                grade TEXT,
                section TEXT,
                school_id TEXT,
                subject TEXT,
                topic TEXT,
                target_label TEXT DEFAULT '',
                author_name TEXT NOT NULL,
                author_email TEXT DEFAULT '',
                tag TEXT DEFAULT 'Observation',
                remark TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS interventions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                target_type TEXT NOT NULL DEFAULT 'student',
                target_label TEXT NOT NULL,
                student_id TEXT,
                grade TEXT,
                section TEXT,
                school_id TEXT,
                region TEXT,
                subject TEXT,
                topic TEXT,
                activity_title TEXT NOT NULL,
                strategy_type TEXT NOT NULL DEFAULT 'Targeted Tutoring',
                description TEXT DEFAULT '',
                assigned_by TEXT NOT NULL,
                assigned_email TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned', 'in_progress', 'completed')),
                baseline_score REAL,
                followup_score REAL,
                followup_date TEXT,
                followup_assessment_name TEXT,
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS faculty_training (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                school_id TEXT,
                school_name TEXT,
                region TEXT,
                grade TEXT,
                subject TEXT,
                topic TEXT,
                struggling_pct REAL DEFAULT 0,
                learner_count INTEGER DEFAULT 0,
                avg_score REAL DEFAULT 0,
                recommended_module TEXT NOT NULL,
                priority TEXT DEFAULT 'High',
                status TEXT NOT NULL DEFAULT 'recommended' CHECK(status IN ('recommended', 'scheduled', 'in_progress', 'completed')),
                scheduled_date TEXT,
                facilitator TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS simulator_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                params_json TEXT NOT NULL,
                results_json TEXT NOT NULL,
                created_by TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS staged_uploads (
                upload_id TEXT PRIMARY KEY,
                file_name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                uploaded_by TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS rejected_recommendations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                recommendation_key TEXT NOT NULL,
                rejected_by TEXT NOT NULL,
                rejected_by_email TEXT DEFAULT '',
                reason TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(dataset_id, recommendation_key, rejected_by_email),
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                user_email TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                meta_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_chat_user_ds ON chat_messages(dataset_id, user_email, id);
            """
        )

        # Additive Phase 4 migrations for existing interventions table
        existing_cols = {
            r[1] for r in conn.execute("PRAGMA table_info(interventions)").fetchall()
        }
        new_cols = [
            ("priority", "TEXT DEFAULT 'Medium'"),
            ("learning_gap", "TEXT DEFAULT ''"),
            ("revision_materials", "TEXT DEFAULT ''"),
            ("practice_exercises", "TEXT DEFAULT ''"),
            ("remedial_sessions", "TEXT DEFAULT ''"),
            ("start_date", "TEXT"),
            ("due_date", "TEXT"),
            ("assigned_teacher", "TEXT DEFAULT ''"),
            ("recommendation_key", "TEXT"),
            ("source_type", "TEXT DEFAULT 'custom'"),
            ("baseline_marks", "REAL"),
            ("baseline_max_marks", "REAL"),
            ("followup_marks", "REAL"),
            ("followup_max_marks", "REAL"),
        ]
        for col_name, col_def in new_cols:
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE interventions ADD COLUMN {col_name} {col_def}")

        # Additive migration: allow 'student' role and student_id on existing users table
        users_sql_row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='users'"
        ).fetchone()
        users_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if users_sql_row and "'student'" not in (users_sql_row[0] or ""):
            conn.execute("PRAGMA foreign_keys=OFF;")
            conn.executescript(
                """
                CREATE TABLE users_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('teacher', 'admin', 'student')),
                    title TEXT DEFAULT '',
                    school_ids_json TEXT DEFAULT '[]',
                    grades_json TEXT DEFAULT '[]',
                    subjects_json TEXT DEFAULT '[]',
                    region TEXT DEFAULT '',
                    student_id TEXT DEFAULT '',
                    is_demo INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                INSERT INTO users_new (id, name, email, password_hash, role, title, school_ids_json, grades_json, subjects_json, region, student_id, is_demo, created_at)
                SELECT id, name, email, password_hash, role, title, school_ids_json, grades_json, subjects_json, region, '', is_demo, created_at FROM users;
                DROP TABLE users;
                ALTER TABLE users_new RENAME TO users;
                """
            )
            conn.execute("PRAGMA foreign_keys=ON;")
        elif "student_id" not in users_cols:
            conn.execute("ALTER TABLE users ADD COLUMN student_id TEXT DEFAULT ''")

        # Additive migration: add optional section, student_name, sheet_name columns to assessments
        assess_cols = {r[1] for r in conn.execute("PRAGMA table_info(assessments)").fetchall()}
        if "section" not in assess_cols:
            conn.execute("ALTER TABLE assessments ADD COLUMN section TEXT")
        if "student_name" not in assess_cols:
            conn.execute("ALTER TABLE assessments ADD COLUMN student_name TEXT")
        if "sheet_name" not in assess_cols:
            conn.execute("ALTER TABLE assessments ADD COLUMN sheet_name TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_assess_class_section ON assessments(dataset_id, grade, section);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_assess_subj_topic ON assessments(dataset_id, subject, topic);")

        # Additive migration: dataset provenance, checksum, version, sheet metadata
        ds_cols = {r[1] for r in conn.execute("PRAGMA table_info(datasets)").fetchall()}
        for cname, cdef in [
            ("file_sha256", "TEXT DEFAULT ''"),
            ("version", "INTEGER DEFAULT 1"),
            ("sheet_name", "TEXT DEFAULT ''"),
            ("sheet_names_json", "TEXT DEFAULT '[]'"),
            ("provenance", "TEXT DEFAULT 'school_upload'"),
            ("original_file_path", "TEXT DEFAULT ''"),
            ("record_summary_json", "TEXT DEFAULT '{}'"),
        ]:
            if cname not in ds_cols:
                conn.execute(f"ALTER TABLE datasets ADD COLUMN {cname} {cdef}")

        # Production tables: import jobs, analytics snapshots, external datasets (OULAD), model registry, audit logs
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS import_jobs (
                job_id TEXT PRIMARY KEY,
                dataset_id INTEGER,
                file_name TEXT NOT NULL,
                file_sha256 TEXT DEFAULT '',
                sheet_name TEXT DEFAULT '',
                status TEXT NOT NULL CHECK(status IN ('queued', 'inspecting', 'validating', 'importing', 'analyzing', 'completed', 'failed')),
                progress_pct INTEGER DEFAULT 0,
                message TEXT DEFAULT '',
                report_json TEXT DEFAULT '{}',
                error_detail TEXT DEFAULT '',
                created_by TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS analytics_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                snapshot_type TEXT NOT NULL,
                scope_key TEXT NOT NULL DEFAULT 'all',
                payload_json TEXT NOT NULL,
                computed_at TEXT NOT NULL,
                UNIQUE(dataset_id, snapshot_type, scope_key),
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS external_datasets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL,
                name TEXT NOT NULL,
                source_url TEXT DEFAULT '',
                license TEXT DEFAULT '',
                version TEXT DEFAULT '',
                domain_note TEXT DEFAULT '',
                files_json TEXT DEFAULT '[]',
                checksums_json TEXT DEFAULT '{}',
                row_summary_json TEXT DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'imported',
                imported_by TEXT DEFAULT '',
                imported_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS model_registry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model_key TEXT NOT NULL UNIQUE,
                algorithm TEXT NOT NULL CHECK(algorithm IN ('logistic_regression', 'random_forest', 'knn')),
                version TEXT NOT NULL,
                source_dataset TEXT NOT NULL,
                external_dataset_id INTEGER,
                target_definition TEXT DEFAULT '',
                feature_schema_json TEXT NOT NULL,
                metrics_json TEXT NOT NULL,
                compatibility_note TEXT DEFAULT '',
                artifact_path TEXT NOT NULL,
                is_active INTEGER DEFAULT 0,
                trained_by TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (external_dataset_id) REFERENCES external_datasets(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_email TEXT DEFAULT '',
                actor_role TEXT DEFAULT '',
                action TEXT NOT NULL,
                resource_type TEXT DEFAULT '',
                resource_id TEXT DEFAULT '',
                details TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);

            CREATE TABLE IF NOT EXISTS teacher_student_assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                teacher_user_id INTEGER NOT NULL,
                student_id TEXT NOT NULL,
                assigned_by TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(teacher_user_id, student_id),
                FOREIGN KEY (teacher_user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_tsa_teacher ON teacher_student_assignments(teacher_user_id);
            """
        )


def log_audit(
    conn: sqlite3.Connection,
    actor_email: str,
    actor_role: str,
    action: str,
    resource_type: str = "",
    resource_id: str = "",
    details: str = "",
) -> None:
    try:
        conn.execute(
            """
            INSERT INTO audit_logs (actor_email, actor_role, action, resource_type, resource_id, details, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (actor_email, actor_role, action, resource_type, str(resource_id), details[:500], utc_now()),
        )
    except Exception:
        pass


def serialize_user(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    return {
        "id": data["id"],
        "name": data["name"],
        "email": data["email"],
        "role": data["role"],
        "title": data.get("title") or "",
        "school_ids": json.loads(data.get("school_ids_json") or "[]"),
        "grades": json.loads(data.get("grades_json") or "[]"),
        "subjects": json.loads(data.get("subjects_json") or "[]"),
        "region": data.get("region") or "",
        "student_id": data.get("student_id") or "",
        "is_demo": bool(data.get("is_demo", 0)),
        "created_at": data["created_at"],
    }


def serialize_dataset(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    return {
        "id": data["id"],
        "name": data["name"],
        "description": data.get("description") or "",
        "source_type": data["source_type"],
        "file_name": data.get("file_name") or "",
        "uploaded_by": data.get("uploaded_by") or "",
        "uploaded_at": data["uploaded_at"],
        "row_count": data["row_count"],
        "skipped_rows": data.get("skipped_rows", 0),
        "duplicate_count": data.get("duplicate_count", 0),
        "quality_score": data.get("quality_score", 100.0),
        "warnings": json.loads(data.get("warnings_json") or "[]"),
        "missing_summary": json.loads(data.get("missing_summary_json") or "{}"),
        "column_mapping": json.loads(data.get("column_mapping_json") or "{}"),
        "schema_flags": json.loads(data.get("schema_flags_json") or "{}"),
        "file_sha256": data.get("file_sha256") or "",
        "version": int(data.get("version") or 1),
        "sheet_name": data.get("sheet_name") or "",
        "sheet_names": json.loads(data.get("sheet_names_json") or "[]"),
        "provenance": data.get("provenance") or ("school_upload" if data["source_type"] == "uploaded" else "legacy_demo"),
        "record_summary": json.loads(data.get("record_summary_json") or "{}"),
        "is_active": bool(data.get("is_active", 0)),
    }


def get_active_dataset(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM datasets WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row is None:
        row = conn.execute("SELECT * FROM datasets ORDER BY id DESC LIMIT 1").fetchone()
    return serialize_dataset(row) if row else None
