"""FastAPI server for EDULERT — Predict Early. Identify Gaps. Improve Learning."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import os
import secrets
import shutil
import time
import zipfile
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .analytics import (
    compute_auto_analytics_bundle,
    compute_class_management_view,
    compute_dashboard_summary,
    compute_learning_gap_groups,
    compute_overall_analysis,
    compute_risk_profiles,
    compute_student_detail,
    compute_student_portal_overview,
    detect_faculty_training_alerts,
    get_filter_options,
    ingest_dataframe,
    inspect_excel_workbook,
    load_filtered_df,
    parse_tabular_file,
    run_what_if_simulation,
    sanitize_csv_cell,
    validate_dataframe,
)
from .oulad import (
    OULAD_DIR,
    REQUIRED_OULAD_FILES,
    list_model_registry,
    predict_oulad_profile,
    train_oulad_models,
    validate_oulad_directory,
)
from .intelligence import (
    clear_intelligence_cache,
    compute_learning_gap_radar,
    compute_performance_analytics,
    run_predictive_risk_engine,
)
from .planner import generate_smart_recommendations
from .assistant import answer_question, get_llm_status, get_suggested_prompts
from .tracker import (
    compute_improvement_tracker,
    generate_followup_template_csv,
    import_followup_assessments,
)
from .database import (
    BASE_DIR,
    get_active_dataset,
    get_db,
    hash_password,
    init_db,
    log_audit,
    serialize_dataset,
    serialize_user,
    utc_now,
    verify_password,
)
from .sample_data import generate_excel_template_bytes, generate_sample_csv_template

def _resolve_writable_dir(preferred: Path, fallback: Path) -> Path:
    try:
        preferred.mkdir(parents=True, exist_ok=True)
        probe = preferred / ".write_probe"
        probe.write_text("", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return preferred
    except OSError:
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


FRONTEND_DIR = BASE_DIR / "frontend"
_RAW_DATA_ROOT = Path(os.environ["EDULERT_DATA_DIR"]) if os.environ.get("EDULERT_DATA_DIR") else BASE_DIR
_DATA_ROOT = _resolve_writable_dir(_RAW_DATA_ROOT, BASE_DIR)
UPLOAD_CACHE_DIR = _resolve_writable_dir(
    Path(os.environ.get("EDULERT_UPLOAD_DIR", str(_DATA_ROOT / "uploads"))),
    BASE_DIR / "uploads",
)
UPLOAD_ARCHIVE_DIR = _resolve_writable_dir(UPLOAD_CACHE_DIR / "archive", BASE_DIR / "uploads" / "archive")
LOG_DIR = _resolve_writable_dir(
    Path(os.environ.get("EDULERT_LOG_DIR", str(_DATA_ROOT / "logs"))),
    BASE_DIR / "logs",
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "edulert.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("edulert")


SESSION_TTL_DAYS = 7
STAGED_TTL_HOURS = 24


def _cleanup_expired(conn) -> None:
    """Remove expired sessions and stale staged upload files."""
    now = datetime.now(timezone.utc)
    sess_cutoff = (now - timedelta(days=SESSION_TTL_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("DELETE FROM sessions WHERE created_at < ?", (sess_cutoff,))

    upload_cutoff = (now - timedelta(hours=STAGED_TTL_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
    old_uploads = conn.execute(
        "SELECT upload_id, file_path FROM staged_uploads WHERE created_at < ?",
        (upload_cutoff,),
    ).fetchall()
    for r in old_uploads:
        try:
            Path(r["file_path"]).unlink(missing_ok=True)
        except Exception:
            pass
        conn.execute("DELETE FROM staged_uploads WHERE upload_id = ?", (r["upload_id"],))


def _can_teacher_access_record(user: dict[str, Any], school_id: str | None, grade: str | None, subject: str | None, author_email: str | None = None) -> bool:
    if user.get("role") == "admin":
        return True
    if author_email and author_email.lower() == user.get("email", "").lower():
        return True
    school_ids = user.get("school_ids") or []
    grades = user.get("grades") or []
    subjects = user.get("subjects") or []
    if school_ids and school_id and school_id not in school_ids:
        return False
    if grades and grade and grade not in grades:
        return False
    if subjects and subject and subject not in subjects:
        return False
    return True


def _get_staged_upload(conn, upload_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM staged_uploads WHERE upload_id = ?", (upload_id,)).fetchone()
    return dict(row) if row else None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with get_db() as conn:
        _cleanup_expired(conn)
        # Optional production bootstrap strictly via environment variables when NO users exist yet
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        env_email = (os.environ.get("EDULERT_ADMIN_EMAIL") or "").strip().lower()
        env_pass = os.environ.get("EDULERT_ADMIN_PASSWORD") or ""
        env_name = (os.environ.get("EDULERT_ADMIN_NAME") or "System Administrator").strip()
        if user_count == 0 and env_email and len(env_pass) >= 8:
            conn.execute(
                """
                INSERT INTO users (name, email, password_hash, role, title, school_ids_json, grades_json, subjects_json, region, student_id, is_demo, created_at)
                VALUES (?, ?, ?, 'admin', 'System Administrator', '[]', '[]', '[]', 'All Regions', '', 0, ?)
                """,
                (env_name, env_email, hash_password(env_pass), utc_now()),
            )
            log_audit(conn, env_email, "admin", "env_bootstrap_admin", "user", env_email, "Initial admin created via environment variables.")
            logger.info("Initial administrator account bootstrapped from environment variables.")
        logger.info("EDULERT started cleanly (no demo data seeded automatically). users=%d", conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
    yield


app = FastAPI(
    title="EDULERT API",
    description="Production Educational Analytics & Early-Warning Platform",
    version="2.0.0",
    lifespan=lifespan,
)


@app.exception_handler(Exception)
async def safe_global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled server error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please try again or contact an administrator."},
    )

_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get("EDULERT_ALLOWED_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000").split(",")
    if o.strip()
]
# Auto-include platform-injected public HTTPS origins on Render / Railway / Fly
_render_url = (os.environ.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
if _render_url and _render_url not in _ALLOWED_ORIGINS:
    _ALLOWED_ORIGINS.append(_render_url)
_railway_host = (os.environ.get("RAILWAY_PUBLIC_DOMAIN") or "").strip()
if _railway_host:
    _r_url = f"https://{_railway_host}".rstrip("/")
    if _r_url not in _ALLOWED_ORIGINS:
        _ALLOWED_ORIGINS.append(_r_url)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


# Simple sliding-window failed-login rate limiter (zero extra deps)
_FAILED_LOGINS: dict[str, list[float]] = defaultdict(list)
_RATE_WINDOW_SEC = float(os.environ.get("EDULERT_LOGIN_WINDOW_SEC", "300"))
_MAX_FAILED_ATTEMPTS = int(os.environ.get("EDULERT_MAX_FAILED_LOGINS", "8"))
_TRUST_PROXY = os.environ.get("EDULERT_TRUST_PROXY", "").strip().lower() in ("1", "true", "yes")


def _get_client_ip(request: Request) -> str:
    """Return real client IP safely: honor X-Forwarded-For ONLY when EDULERT_TRUST_PROXY=true."""
    if _TRUST_PROXY:
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check_login_rate_limit(key: str) -> None:
    now = time.time()
    recent = [t for t in _FAILED_LOGINS[key] if now - t < _RATE_WINDOW_SEC]
    _FAILED_LOGINS[key] = recent
    if len(recent) >= _MAX_FAILED_ATTEMPTS:
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts. Please wait a few minutes and try again.",
        )


def _record_login_failure(key: str) -> None:
    _FAILED_LOGINS[key].append(time.time())


def _clear_login_failures(key: str) -> None:
    _FAILED_LOGINS.pop(key, None)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


# ---------------------------------------------------------------------------
# Auth Dependencies
# ---------------------------------------------------------------------------

def _extract_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return authorization.strip()


def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    token = _extract_token(authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT u.*, s.created_at AS session_created_at FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=401, detail="Session expired or invalid. Please sign in again.")
        cutoff = (datetime.now(timezone.utc) - timedelta(days=SESSION_TTL_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
        if row["session_created_at"] < cutoff:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
        return serialize_user(row)


def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Administrator access is required for this action.")
    return user


def require_educator(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user["role"] not in ("teacher", "admin"):
        raise HTTPException(status_code=403, detail="Teacher or Administrator access is required for this resource.")
    return user


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------

class LoginRequest(BaseModel):
    email: str = ""
    password: str
    portal: str | None = Field(default=None, pattern="^(admin|teacher|student)$")
    student_id: str | None = None


class BootstrapAdminRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)
    title: str = "System Administrator"


class RevalidateRequest(BaseModel):
    upload_id: str
    mapping: dict[str, str]
    sheet_name: str | None = None


class CommitDatasetRequest(BaseModel):
    upload_id: str
    dataset_name: str
    description: str = ""
    mapping: dict[str, str]
    sheet_name: str | None = None
    drop_duplicates: bool = True
    skip_invalid_rows: bool = True
    activate: bool = True
    allow_duplicate_file: bool = False
    skip_invalid_rows: bool = True
    activate: bool = True


class RemarkCreate(BaseModel):
    student_id: str | None = None
    grade: str | None = None
    school_id: str | None = None
    subject: str | None = None
    topic: str | None = None
    target_label: str = ""
    tag: str = "Observation"
    remark: str


class InterventionCreate(BaseModel):
    target_type: str = "student"
    target_label: str
    student_id: str | None = None
    grade: str | None = None
    school_id: str | None = None
    region: str | None = None
    subject: str | None = None
    topic: str | None = None
    activity_title: str
    strategy_type: str = "Targeted Tutoring"
    description: str = ""
    status: str = "planned"
    baseline_score: float | None = None
    followup_score: float | None = None
    baseline_marks: float | None = None
    baseline_max_marks: float | None = None
    followup_marks: float | None = None
    followup_max_marks: float | None = None
    followup_date: str | None = None
    followup_assessment_name: str | None = None
    notes: str = ""
    priority: str = "Medium"
    learning_gap: str = ""
    revision_materials: str = ""
    practice_exercises: str = ""
    remedial_sessions: str = ""
    start_date: str | None = None
    due_date: str | None = None
    assigned_teacher: str = ""
    recommendation_key: str | None = None
    source_type: str = "custom"


class InterventionUpdate(BaseModel):
    status: str | None = None
    target_label: str | None = None
    grade: str | None = None
    subject: str | None = None
    topic: str | None = None
    baseline_score: float | None = None
    followup_score: float | None = None
    baseline_marks: float | None = None
    baseline_max_marks: float | None = None
    followup_marks: float | None = None
    followup_max_marks: float | None = None
    followup_date: str | None = None
    followup_assessment_name: str | None = None
    notes: str | None = None
    activity_title: str | None = None
    strategy_type: str | None = None
    priority: str | None = None
    learning_gap: str | None = None
    revision_materials: str | None = None
    practice_exercises: str | None = None
    remedial_sessions: str | None = None
    start_date: str | None = None
    due_date: str | None = None
    assigned_teacher: str | None = None


class RecommendationRejectRequest(BaseModel):
    recommendation_key: str
    reason: str = ""


class FacultyTrainingCreate(BaseModel):
    school_id: str | None = None
    school_name: str | None = None
    region: str | None = None
    grade: str | None = None
    subject: str | None = None
    topic: str | None = None
    struggling_pct: float = 0.0
    learner_count: int = 0
    avg_score: float = 0.0
    recommended_module: str
    priority: str = "High"
    status: str = "scheduled"
    scheduled_date: str | None = None
    facilitator: str = ""
    notes: str = ""


class FacultyTrainingUpdate(BaseModel):
    status: str | None = None
    scheduled_date: str | None = None
    facilitator: str | None = None
    notes: str | None = None


class SimulatorParams(BaseModel):
    scenario_name: str = "Custom Scenario"
    region: str = "all"
    grade: str = "all"
    subject: str = "all"
    topic: str = "all"
    proficiency_threshold: float = 50.0
    tutoring_hours: float = 2.0
    resource_allocation: float = 50.0
    remedial_coverage: float = 60.0
    faculty_training_adoption: float = 50.0
    extra_checkins: float = 1.0
    assumed_session_effect: float = 8.5
    assumed_resource_effect: float = 4.0
    assumed_faculty_effect: float = 6.5
    assumed_checkin_effect: float = 3.2


class SnapshotCreate(BaseModel):
    name: str
    params: SimulatorParams
    results: dict[str, Any]


class UserCreate(BaseModel):
    name: str
    email: str
    password: str = "edulert123"
    role: str = Field(..., pattern="^(teacher|admin|student)$")
    title: str = ""
    school_ids: list[str] = Field(default_factory=list)
    grades: list[str] = Field(default_factory=list)
    subjects: list[str] = Field(default_factory=list)
    region: str = ""
    student_id: str = ""


class UserUpdate(BaseModel):
    name: str | None = None
    role: str | None = None
    title: str | None = None
    school_ids: list[str] | None = None
    grades: list[str] | None = None
    subjects: list[str] | None = None
    region: str | None = None
    student_id: str | None = None


# ---------------------------------------------------------------------------
# Root & Health
# ---------------------------------------------------------------------------

@app.get("/")
def serve_index():
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        return PlainTextResponse("EDULERT frontend not found.")
    return FileResponse(str(index_path))


@app.get("/api/health")
def health():
    with get_db() as conn:
        ds = get_active_dataset(conn)
    return {"status": "ok", "active_dataset": ds["name"] if ds else None}


# ---------------------------------------------------------------------------
# Auth Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/auth/setup-status")
def auth_setup_status():
    """Report whether first-run administrator setup is needed (leaks zero user secrets)."""
    with get_db() as conn:
        user_count = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        ds_count = int(conn.execute("SELECT COUNT(*) FROM datasets WHERE source_type = 'uploaded'").fetchone()[0])
    return {
        "needs_setup": user_count == 0,
        "has_dataset": ds_count > 0,
    }


@app.post("/api/auth/bootstrap-admin")
def bootstrap_admin(payload: BootstrapAdminRequest):
    """Create the initial administrator account ONLY when no users exist in the database."""
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    with get_db() as conn:
        existing_count = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        if existing_count > 0:
            raise HTTPException(status_code=403, detail="Initial setup is already completed. Please sign in normally.")
        cur = conn.execute(
            """
            INSERT INTO users (name, email, password_hash, role, title, school_ids_json, grades_json, subjects_json, region, student_id, is_demo, created_at)
            VALUES (?, ?, ?, 'admin', ?, '[]', '[]', '[]', 'All Regions', '', 0, ?)
            """,
            (payload.name.strip(), email, hash_password(payload.password), payload.title.strip() or "System Administrator", utc_now()),
        )
        uid = int(cur.lastrowid)
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)", (token, uid, utc_now()))
        log_audit(conn, email, "admin", "bootstrap_admin", "user", uid, "Created initial administrator account.")
        row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return {"token": token, "user": serialize_user(row)}


@app.post("/api/auth/login")
def login(payload: LoginRequest, request: Request):
    portal = payload.portal
    client_ip = _get_client_ip(request)
    if portal == "student":
        sid = (payload.student_id or payload.email or "").strip()
        if not sid:
            raise HTTPException(status_code=400, detail="Please enter your Student ID / Roll Number.")
        rate_key = f"{client_ip}:stu:{sid.lower()}"
        _check_login_rate_limit(rate_key)
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE role = 'student' AND LOWER(student_id) = LOWER(?)",
                (sid,),
            ).fetchone()
            if not row or not verify_password(payload.password, row["password_hash"]):
                _record_login_failure(rate_key)
                raise HTTPException(status_code=401, detail="Invalid Student ID or password.")
            _clear_login_failures(rate_key)
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                (token, row["id"], utc_now()),
            )
            log_audit(conn, row["email"], "student", "login", "session", row["id"], f"Student portal sign-in ({sid}) from {client_ip}")
            return {"token": token, "user": serialize_user(row)}

    email = payload.email.strip().lower()
    if not email or "@" not in email:
        label = "Faculty Email" if portal == "teacher" else "Administrator Email"
        raise HTTPException(status_code=400, detail=f"Please enter a valid {label}.")
    rate_key = f"{client_ip}:{email}"
    _check_login_rate_limit(rate_key)
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE LOWER(email) = ?",
            (email,),
        ).fetchone()
        if not row or not verify_password(payload.password, row["password_hash"]):
            _record_login_failure(rate_key)
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        if portal and row["role"] != portal:
            _record_login_failure(rate_key)
            raise HTTPException(
                status_code=403,
                detail=f"This account belongs to the {row['role'].title()} Portal. Please switch to the {row['role'].title()} Portal tab to sign in.",
            )
        _clear_login_failures(rate_key)
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, row["id"], utc_now()),
        )
        log_audit(conn, email, row["role"], "login", "session", row["id"], f"Signed in via {portal or row['role']} portal from {client_ip}")
        return {"token": token, "user": serialize_user(row)}


@app.post("/api/auth/logout")
def logout(authorization: str | None = Header(default=None)):
    token = _extract_token(authorization)
    if token:
        with get_db() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    return {"status": "signed_out"}


@app.get("/api/auth/me")
def me(user: dict[str, Any] = Depends(get_current_user)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
    return {"user": user, "active_dataset": ds}


# ---------------------------------------------------------------------------
# Dashboard & Analytics Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/dashboard/filters")
def dashboard_filters(user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {
                "options": {"regions": [], "schools": [], "grades": [], "sections": [], "subjects": [], "topics": [], "assessment_names": [], "academic_years": [], "genders": []},
                "schema_flags": {},
                "dataset": None,
            }
        opts = get_filter_options(conn, ds["id"], user=user if user["role"] == "teacher" else None)
    return {"options": opts, "schema_flags": ds["schema_flags"], "dataset": ds}


@app.get("/api/dashboard/summary")
def dashboard_summary(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    section: str = Query("all"),
    subject: str = Query("all"),
    topic: str = Query("all"),
    academic_year: str = Query("all"),
    gender: str = Query("all"),
    proficiency_threshold: float = Query(50.0, ge=10.0, le=95.0),
    mastery_threshold: float = Query(75.0, ge=20.0, le=100.0),
    at_risk_threshold: float = Query(45.0, ge=5.0, le=90.0),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {
        "region": region,
        "school_id": school_id,
        "grade": grade,
        "section": section,
        "subject": subject,
        "topic": topic,
        "academic_year": academic_year,
        "gender": gender,
    }
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {
                "empty": True,
                "no_dataset": True,
                "message": "No educational dataset has been uploaded yet. Upload an Excel or CSV file to begin analysis.",
            }
        summary = compute_dashboard_summary(
            conn,
            ds,
            user,
            filters=filters,
            proficiency_threshold=proficiency_threshold,
            mastery_threshold=mastery_threshold,
            at_risk_threshold=at_risk_threshold,
        )
    return summary


@app.get("/api/risk-profiles")
def list_risk_profiles(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    section: str = Query("all"),
    subject: str = Query("all"),
    topic: str = Query("all"),
    academic_year: str = Query("all"),
    risk_level: str = Query("all"),
    search: str = Query(""),
    proficiency_threshold: float = Query(50.0),
    at_risk_threshold: float = Query(45.0),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {
        "region": region,
        "school_id": school_id,
        "grade": grade,
        "section": section,
        "subject": subject,
        "topic": topic,
        "academic_year": academic_year,
    }
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {"entity_mode": "student", "profiles": [], "counts": {"high_risk": 0, "watchlist": 0, "on_track": 0, "total": 0}}
        df = load_filtered_df(
            conn,
            ds["id"],
            user=user,
            filters=filters,
            respect_teacher_scope=(user["role"] == "teacher"),
        )
        res = compute_risk_profiles(
            df,
            ds["schema_flags"],
            proficiency_threshold=proficiency_threshold,
            at_risk_threshold=at_risk_threshold,
        )

    profiles = res["profiles"]
    if risk_level != "all":
        profiles = [p for p in profiles if p["risk_level"].lower() == risk_level.lower()]
    if search.strip():
        q = search.strip().lower()
        profiles = [
            p for p in profiles
            if q in p["label"].lower()
            or q in p["grade"].lower()
            or q in p["weakest_subject"].lower()
            or q in p["weakest_topic"].lower()
            or q in p["school_name"].lower()
        ]
    return {
        "entity_mode": res["entity_mode"],
        "counts": res["counts"],
        "profiles": profiles,
    }


@app.get("/api/entities/{entity_id:path}")
def entity_detail(
    entity_id: str,
    proficiency_threshold: float = Query(50.0),
    user: dict[str, Any] = Depends(require_educator),
):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        detail = compute_student_detail(
            conn,
            ds["id"],
            entity_id,
            ds["schema_flags"],
            proficiency_threshold=proficiency_threshold,
        )
        if not detail:
            raise HTTPException(status_code=404, detail="Student or group record not found.")
        if user["role"] == "teacher":
            p = detail["profile"]
            if not _can_teacher_access_record(user, p.get("school_id"), p.get("grade"), None):
                raise HTTPException(status_code=403, detail="This learner or group is outside your assigned classes.")
    return detail


# ---------------------------------------------------------------------------
# Phase 3: Learning Analytics & Predictive Intelligence Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/intelligence/gap-radar")
def intelligence_gap_radar(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    subject: str = Query("all"),
    assessment_name: str = Query("all"),
    academic_year: str = Query("all"),
    proficiency_threshold: float = Query(50.0, ge=10.0, le=95.0),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {
        "region": region,
        "school_id": school_id,
        "grade": grade,
        "subject": subject,
        "assessment_name": assessment_name,
        "academic_year": academic_year,
    }
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        return compute_learning_gap_radar(
            conn, ds, user, filters=filters, proficiency_threshold=proficiency_threshold
        )


@app.get("/api/intelligence/performance")
def intelligence_performance(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    subject: str = Query("all"),
    assessment_name: str = Query("all"),
    academic_year: str = Query("all"),
    proficiency_threshold: float = Query(50.0, ge=10.0, le=95.0),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {
        "region": region,
        "school_id": school_id,
        "grade": grade,
        "subject": subject,
        "assessment_name": assessment_name,
        "academic_year": academic_year,
    }
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        return compute_performance_analytics(
            conn, ds, user, filters=filters, proficiency_threshold=proficiency_threshold
        )


@app.get("/api/intelligence/predictive-risk")
def intelligence_predictive_risk(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    subject: str = Query("all"),
    academic_year: str = Query("all"),
    proficiency_threshold: float = Query(50.0, ge=10.0, le=95.0),
    at_risk_threshold: float = Query(50.0, ge=15.0, le=90.0),
    model: str = Query("auto", pattern="^(auto|logistic_regression|random_forest|rule_based)$"),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {
        "region": region,
        "school_id": school_id,
        "grade": grade,
        "subject": subject,
        "academic_year": academic_year,
    }
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        return run_predictive_risk_engine(
            conn,
            ds,
            user,
            filters=filters,
            proficiency_threshold=proficiency_threshold,
            at_risk_threshold=at_risk_threshold,
            model_choice=model,
        )


@app.get("/api/faculty-alerts")
def faculty_alerts(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    subject: str = Query("all"),
    proficiency_threshold: float = Query(50.0),
    struggling_pct_trigger: float = Query(45.0, ge=20.0, le=90.0),
    min_learners: int = Query(4, ge=2, le=50),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {
        "region": region,
        "school_id": school_id,
        "grade": grade,
        "subject": subject,
    }
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {"alerts": [], "training_plans": []}
        df = load_filtered_df(
            conn,
            ds["id"],
            user=user,
            filters=filters,
            respect_teacher_scope=(user["role"] == "teacher"),
        )
        alerts = detect_faculty_training_alerts(
            df,
            ds["schema_flags"],
            proficiency_threshold=proficiency_threshold,
            struggling_pct_trigger=struggling_pct_trigger,
            min_learners=min_learners,
        )
        plans = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM faculty_training WHERE dataset_id = ? ORDER BY updated_at DESC, id DESC",
                (ds["id"],),
            ).fetchall()
        ]
    # Attach matched plan status if exists
    plan_lookup = {
        (p.get("school_id") or p.get("school_name"), p.get("grade"), p.get("subject"), p.get("topic")): p
        for p in plans
    }
    for a in alerts:
        match = plan_lookup.get((a.get("school_id") or a.get("school_name"), a.get("grade"), a.get("subject"), a.get("topic")))
        a["training_plan"] = match
    return {"alerts": alerts, "training_plans": plans}


# ---------------------------------------------------------------------------
# Faculty Training Plans CRUD
# ---------------------------------------------------------------------------

@app.get("/api/faculty-training")
def list_faculty_training(user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {"plans": []}
        sql = "SELECT * FROM faculty_training WHERE dataset_id = ?"
        params: list[Any] = [ds["id"]]
        if user["role"] == "teacher" and user.get("school_ids"):
            ph = ",".join("?" for _ in user["school_ids"])
            sql += f" AND school_id IN ({ph})"
            params.extend(user["school_ids"])
        sql += " ORDER BY updated_at DESC, id DESC"
        rows = conn.execute(sql, params).fetchall()
    return {"plans": [dict(r) for r in rows]}


@app.post("/api/faculty-training")
def create_faculty_training(
    payload: FacultyTrainingCreate,
    user: dict[str, Any] = Depends(require_admin),
):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        now = utc_now()
        cur = conn.execute(
            """
            INSERT INTO faculty_training (
                dataset_id, school_id, school_name, region, grade, subject, topic,
                struggling_pct, learner_count, avg_score, recommended_module,
                priority, status, scheduled_date, facilitator, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ds["id"],
                payload.school_id,
                payload.school_name,
                payload.region,
                payload.grade,
                payload.subject,
                payload.topic,
                payload.struggling_pct,
                payload.learner_count,
                payload.avg_score,
                payload.recommended_module,
                payload.priority,
                payload.status,
                payload.scheduled_date,
                payload.facilitator,
                payload.notes,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM faculty_training WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@app.patch("/api/faculty-training/{plan_id}")
def update_faculty_training(
    plan_id: int,
    payload: FacultyTrainingUpdate,
    user: dict[str, Any] = Depends(require_admin),
):
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM faculty_training WHERE id = ?", (plan_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Training plan not found.")
        updates = {k: v for k, v in payload.model_dump().items() if v is not None}
        # Auto-derive % when marks + max_marks are supplied
        bm = updates.get("baseline_marks", existing["baseline_marks"])
        bmx = updates.get("baseline_max_marks", existing["baseline_max_marks"])
        if bm is not None and bmx and bmx > 0 and ("baseline_marks" in updates or "baseline_max_marks" in updates):
            updates["baseline_score"] = round((float(bm) / float(bmx)) * 100.0, 1)
        fm = updates.get("followup_marks", existing["followup_marks"])
        fmx = updates.get("followup_max_marks", existing["followup_max_marks"])
        if fm is not None and fmx and fmx > 0 and ("followup_marks" in updates or "followup_max_marks" in updates):
            updates["followup_score"] = round((float(fm) / float(fmx)) * 100.0, 1)
        if not updates:
            return dict(existing)
        updates["updated_at"] = utc_now()
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(
            f"UPDATE faculty_training SET {set_clause} WHERE id = ?",
            (*updates.values(), plan_id),
        )
        row = conn.execute("SELECT * FROM faculty_training WHERE id = ?", (plan_id,)).fetchone()
    return dict(row)


@app.delete("/api/faculty-training/{plan_id}")
def delete_faculty_training(plan_id: int, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        conn.execute("DELETE FROM faculty_training WHERE id = ?", (plan_id,))
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Teacher Remarks CRUD
# ---------------------------------------------------------------------------

@app.get("/api/remarks")
def list_remarks(
    student_id: str | None = Query(default=None),
    user: dict[str, Any] = Depends(require_educator),
):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {"remarks": []}
        sql = "SELECT * FROM teacher_remarks WHERE dataset_id = ?"
        params: list[Any] = [ds["id"]]
        if student_id:
            sql += " AND student_id = ?"
            params.append(student_id)
        if user["role"] == "teacher" and user.get("school_ids"):
            ph = ",".join("?" for _ in user["school_ids"])
            sql += f" AND (school_id IN ({ph}) OR LOWER(author_email) = LOWER(?))"
            params.extend(user["school_ids"])
            params.append(user["email"])
        sql += " ORDER BY created_at DESC, id DESC LIMIT 100"
        rows = conn.execute(sql, params).fetchall()
    return {"remarks": [dict(r) for r in rows]}


@app.post("/api/remarks")
def create_remark(payload: RemarkCreate, user: dict[str, Any] = Depends(require_educator)):
    if not payload.remark.strip():
        raise HTTPException(status_code=400, detail="Remark text cannot be empty.")
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        label = payload.target_label or payload.student_id or f"{payload.grade or 'Class'} — {payload.subject or 'General'}"
        cur = conn.execute(
            """
            INSERT INTO teacher_remarks (
                dataset_id, student_id, grade, school_id, subject, topic,
                target_label, author_name, author_email, tag, remark, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ds["id"],
                payload.student_id,
                payload.grade,
                payload.school_id,
                payload.subject,
                payload.topic,
                label,
                user["name"],
                user["email"],
                payload.tag,
                payload.remark.strip(),
                utc_now(),
            ),
        )
        row = conn.execute("SELECT * FROM teacher_remarks WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@app.delete("/api/remarks/{remark_id}")
def delete_remark(remark_id: int, user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM teacher_remarks WHERE id = ?", (remark_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Remark not found.")
        if user["role"] != "admin" and (existing["author_email"] or "").lower() != user["email"].lower():
            raise HTTPException(status_code=403, detail="You can only delete remarks that you created.")
        conn.execute("DELETE FROM teacher_remarks WHERE id = ?", (remark_id,))
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Interventions & Follow-Up CRUD + Effectiveness Metrics
# ---------------------------------------------------------------------------

@app.get("/api/planner/recommendations")
def planner_recommendations(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    subject: str = Query("all"),
    topic: str = Query("all"),
    priority: str = Query("all"),
    proficiency_threshold: float = Query(50.0, ge=10.0, le=95.0),
    include_rejected: bool = Query(False),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {
        "region": region,
        "school_id": school_id,
        "grade": grade,
        "subject": subject,
        "topic": topic,
        "priority": priority,
    }
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        return generate_smart_recommendations(
            conn,
            ds,
            user,
            filters=filters,
            proficiency_threshold=proficiency_threshold,
            include_rejected=include_rejected,
        )


@app.post("/api/planner/recommendations/reject")
def reject_recommendation(
    payload: RecommendationRejectRequest,
    user: dict[str, Any] = Depends(require_educator),
):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        conn.execute(
            """
            INSERT INTO rejected_recommendations (dataset_id, recommendation_key, rejected_by, rejected_by_email, reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(dataset_id, recommendation_key, rejected_by_email)
            DO UPDATE SET reason = excluded.reason, created_at = excluded.created_at
            """,
            (ds["id"], payload.recommendation_key, user["name"], user["email"], payload.reason.strip(), utc_now()),
        )
    return {"rejected": True, "recommendation_key": payload.recommendation_key}


@app.delete("/api/planner/recommendations/reject/{rec_key:path}")
def restore_recommendation(rec_key: str, user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        conn.execute(
            """
            DELETE FROM rejected_recommendations
            WHERE dataset_id = ? AND recommendation_key = ? AND (LOWER(rejected_by_email) = LOWER(?) OR ? = 1)
            """,
            (ds["id"], rec_key, user["email"], 1 if user["role"] == "admin" else 0),
        )
    return {"restored": True}


@app.get("/api/interventions")
def list_interventions(
    status: str = Query("all"),
    priority: str = Query("all"),
    user: dict[str, Any] = Depends(require_educator),
):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {"interventions": [], "stats": {}}
        sql = "SELECT * FROM interventions WHERE dataset_id = ?"
        params: list[Any] = [ds["id"]]
        if user["role"] == "teacher" and user.get("school_ids"):
            ph = ",".join("?" for _ in user["school_ids"])
            sql += f" AND (school_id IN ({ph}) OR assigned_email = ?)"
            params.extend(user["school_ids"])
            params.append(user["email"])
        if status != "all":
            norm_st = "planned" if status.lower() == "pending" else status.lower()
            sql += " AND status = ?"
            params.append(norm_st)
        if priority != "all":
            sql += " AND LOWER(COALESCE(priority, 'Medium')) = LOWER(?)"
            params.append(priority)
        sql += " ORDER BY updated_at DESC, id DESC"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    # Compute strategy effectiveness & priority distribution
    gains_all = []
    by_strategy: dict[str, list[float]] = {}
    by_priority = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for r in rows:
        pr = r.get("priority") or "Medium"
        if pr not in by_priority:
            pr = "Medium"
        r["priority"] = pr
        r["status_label"] = "Pending" if r["status"] == "planned" else ("In Progress" if r["status"] == "in_progress" else "Completed")
        by_priority[pr] += 1
        if r.get("baseline_score") is not None and r.get("followup_score") is not None:
            delta = round(float(r["followup_score"]) - float(r["baseline_score"]), 1)
            r["gain"] = delta
            gains_all.append(delta)
            by_strategy.setdefault(r["strategy_type"], []).append(delta)
        else:
            r["gain"] = None

    strategy_stats = [
        {
            "strategy_type": st,
            "avg_gain": round(float(np.mean(vals)), 1),
            "count": len(vals),
            "positive_pct": round(float(sum(1 for v in vals if v > 0) / len(vals) * 100.0), 1),
        }
        for st, vals in by_strategy.items()
    ]
    strategy_stats.sort(key=lambda x: -x["avg_gain"])

    stats = {
        "total": len(rows),
        "planned": sum(1 for r in rows if r["status"] == "planned"),
        "pending": sum(1 for r in rows if r["status"] == "planned"),
        "in_progress": sum(1 for r in rows if r["status"] == "in_progress"),
        "completed": sum(1 for r in rows if r["status"] == "completed"),
        "by_priority": by_priority,
        "measured_count": len(gains_all),
        "avg_gain": round(float(np.mean(gains_all)), 1) if gains_all else None,
        "improved_pct": round(float(sum(1 for g in gains_all if g > 0) / len(gains_all) * 100.0), 1) if gains_all else None,
        "strategy_stats": strategy_stats,
    }
    return {"interventions": rows, "stats": stats}


@app.post("/api/interventions")
def create_intervention(payload: InterventionCreate, user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        now = utc_now()
        raw_st = (payload.status or "planned").lower()
        status = "planned" if raw_st in ("planned", "pending") else (raw_st if raw_st in ("in_progress", "completed") else "planned")
        priority = payload.priority if payload.priority in ("Critical", "High", "Medium", "Low") else "Medium"
        b_score = payload.baseline_score
        if payload.baseline_marks is not None and payload.baseline_max_marks and payload.baseline_max_marks > 0:
            b_score = round((payload.baseline_marks / payload.baseline_max_marks) * 100.0, 1)
        f_score = payload.followup_score
        if payload.followup_marks is not None and payload.followup_max_marks and payload.followup_max_marks > 0:
            f_score = round((payload.followup_marks / payload.followup_max_marks) * 100.0, 1)
        cur = conn.execute(
            """
            INSERT INTO interventions (
                dataset_id, target_type, target_label, student_id, grade, school_id, region,
                subject, topic, activity_title, strategy_type, description,
                assigned_by, assigned_email, status, baseline_score, followup_score,
                baseline_marks, baseline_max_marks, followup_marks, followup_max_marks,
                followup_date, followup_assessment_name, notes,
                priority, learning_gap, revision_materials, practice_exercises,
                remedial_sessions, start_date, due_date, assigned_teacher,
                recommendation_key, source_type, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ds["id"],
                payload.target_type,
                payload.target_label,
                payload.student_id,
                payload.grade,
                payload.school_id,
                payload.region,
                payload.subject,
                payload.topic,
                payload.activity_title.strip(),
                payload.strategy_type,
                payload.description,
                user["name"],
                user["email"],
                status,
                b_score,
                f_score,
                payload.baseline_marks,
                payload.baseline_max_marks,
                payload.followup_marks,
                payload.followup_max_marks,
                payload.followup_date,
                payload.followup_assessment_name,
                payload.notes,
                priority,
                payload.learning_gap,
                payload.revision_materials,
                payload.practice_exercises,
                payload.remedial_sessions,
                payload.start_date,
                payload.due_date,
                payload.assigned_teacher or user["name"],
                payload.recommendation_key,
                payload.source_type if payload.source_type in ("recommended", "custom") else "custom",
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM interventions WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@app.patch("/api/interventions/{intervention_id}")
def update_intervention(
    intervention_id: int,
    payload: InterventionUpdate,
    user: dict[str, Any] = Depends(require_educator),
):
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM interventions WHERE id = ?", (intervention_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Intervention not found.")
        if user["role"] == "teacher" and not _can_teacher_access_record(
            user, existing["school_id"], existing["grade"], existing["subject"], existing["assigned_email"]
        ):
            raise HTTPException(status_code=403, detail="You do not have permission to edit this intervention.")
        updates = {k: v for k, v in payload.model_dump().items() if v is not None}
        # Auto-derive % when marks + max_marks are supplied
        bm = updates.get("baseline_marks", existing["baseline_marks"])
        bmx = updates.get("baseline_max_marks", existing["baseline_max_marks"])
        if bm is not None and bmx and bmx > 0 and ("baseline_marks" in updates or "baseline_max_marks" in updates):
            updates["baseline_score"] = round((float(bm) / float(bmx)) * 100.0, 1)
        fm = updates.get("followup_marks", existing["followup_marks"])
        fmx = updates.get("followup_max_marks", existing["followup_max_marks"])
        if fm is not None and fmx and fmx > 0 and ("followup_marks" in updates or "followup_max_marks" in updates):
            updates["followup_score"] = round((float(fm) / float(fmx)) * 100.0, 1)
        if "status" in updates:
            norm = updates["status"].lower()
            if norm == "pending":
                norm = "planned"
            if norm not in ("planned", "in_progress", "completed"):
                raise HTTPException(status_code=400, detail="Invalid status.")
            updates["status"] = norm
        if "priority" in updates and updates["priority"] not in ("Critical", "High", "Medium", "Low"):
            raise HTTPException(status_code=400, detail="Invalid priority level.")
        if updates.get("followup_score") is not None and "status" not in updates:
            updates["status"] = "completed"
        if not updates:
            return dict(existing)
        updates["updated_at"] = utc_now()
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(
            f"UPDATE interventions SET {set_clause} WHERE id = ?",
            (*updates.values(), intervention_id),
        )
        row = conn.execute("SELECT * FROM interventions WHERE id = ?", (intervention_id,)).fetchone()
    return dict(row)


@app.delete("/api/interventions/{intervention_id}")
def delete_intervention(intervention_id: int, user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM interventions WHERE id = ?", (intervention_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Intervention not found.")
        if user["role"] == "teacher" and (existing["assigned_email"] or "").lower() != user["email"].lower():
            if not _can_teacher_access_record(user, existing["school_id"], existing["grade"], existing["subject"], existing["assigned_email"]):
                raise HTTPException(status_code=403, detail="You can only delete interventions within your assigned classes.")
        conn.execute("DELETE FROM interventions WHERE id = ?", (intervention_id,))
    return {"deleted": True}


class AssistantChatRequest(BaseModel):
    message: str


# ---------------------------------------------------------------------------
# Phase 6: AI Educational Assistant Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/assistant/status")
def assistant_status(user: dict[str, Any] = Depends(require_educator)):
    return get_llm_status()


@app.get("/api/assistant/prompts")
def assistant_prompts(user: dict[str, Any] = Depends(require_educator)):
    return {"role": user["role"], "prompts": get_suggested_prompts(user["role"])}


@app.get("/api/assistant/history")
def assistant_history(user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {"messages": []}
        rows = conn.execute(
            """
            SELECT id, role, content, meta_json, created_at
            FROM chat_messages
            WHERE dataset_id = ? AND LOWER(user_email) = LOWER(?)
            ORDER BY id ASC
            LIMIT 100
            """,
            (ds["id"], user["email"]),
        ).fetchall()
    messages = [
        {
            "id": r["id"],
            "role": r["role"],
            "content": r["content"],
            "meta": json.loads(r["meta_json"] or "{}"),
            "created_at": r["created_at"],
        }
        for r in rows
    ]
    return {"messages": messages, "dataset_id": ds["id"]}


@app.post("/api/assistant/chat")
def assistant_chat(payload: AssistantChatRequest, user: dict[str, Any] = Depends(require_educator)):
    msg = (payload.message or "").strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    if len(msg) > 1000:
        raise HTTPException(status_code=400, detail="Message is too long (maximum 1,000 characters).")
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset loaded.")
        now = utc_now()
        conn.execute(
            "INSERT INTO chat_messages (dataset_id, user_email, role, content, meta_json, created_at) VALUES (?, ?, 'user', ?, '{}', ?)",
            (ds["id"], user["email"], msg, now),
        )
        result = answer_question(conn, ds, user, msg)
        cur = conn.execute(
            "INSERT INTO chat_messages (dataset_id, user_email, role, content, meta_json, created_at) VALUES (?, ?, 'assistant', ?, ?, ?)",
            (ds["id"], user["email"], result["content"], json.dumps(result), utc_now()),
        )
        msg_id = int(cur.lastrowid)
    return {
        "id": msg_id,
        "role": "assistant",
        "content": result["content"],
        "meta": result,
        "created_at": utc_now(),
    }


@app.delete("/api/assistant/history")
def assistant_clear_history(user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if ds:
            conn.execute(
                "DELETE FROM chat_messages WHERE dataset_id = ? AND LOWER(user_email) = LOWER(?)",
                (ds["id"], user["email"]),
            )
    return {"cleared": True}


# ---------------------------------------------------------------------------
# Phase 5: Learning Improvement Tracker & Follow-Up Import Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/tracker")
def get_improvement_tracker(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    subject: str = Query("all"),
    topic: str = Query("all"),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {"region": region, "school_id": school_id, "grade": grade, "subject": subject, "topic": topic}
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        return compute_improvement_tracker(conn, ds, user, filters=filters)


@app.get("/api/tracker/followup-template")
def download_followup_template(user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        csv_text = generate_followup_template_csv(conn, ds["id"], user)
    return StreamingResponse(
        io.BytesIO(csv_text.encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="edulert_followup_template.csv"'},
    )


@app.post("/api/tracker/upload-followup")
async def upload_followup_csv(
    file: UploadFile = File(...),
    user: dict[str, Any] = Depends(require_educator),
):
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size exceeds 25 MB limit.")
    filename = Path(file.filename or "followup.csv").name
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext not in ("csv", "txt", "xlsx", "xlsm"):
        raise HTTPException(status_code=400, detail="Please upload a .csv or .xlsx file.")
    try:
        with get_db() as conn:
            ds = get_active_dataset(conn)
            if not ds:
                raise HTTPException(status_code=404, detail="No active dataset.")
            return import_followup_assessments(conn, ds["id"], raw_bytes, filename, user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------------------------------------------------------------------
# What-If Education Simulator
# ---------------------------------------------------------------------------

@app.post("/api/simulator/run")
def simulator_run(payload: SimulatorParams, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        return run_what_if_simulation(conn, ds, payload.model_dump())


@app.get("/api/simulator/snapshots")
def list_snapshots(user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {"snapshots": []}
        rows = conn.execute(
            "SELECT * FROM simulator_snapshots WHERE dataset_id = ? ORDER BY id DESC LIMIT 12",
            (ds["id"],),
        ).fetchall()
    return {
        "snapshots": [
            {
                "id": r["id"],
                "name": r["name"],
                "params": json.loads(r["params_json"]),
                "results": json.loads(r["results_json"]),
                "created_by": r["created_by"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }


@app.post("/api/simulator/snapshots")
def save_snapshot(payload: SnapshotCreate, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No active dataset.")
        cur = conn.execute(
            """
            INSERT INTO simulator_snapshots (dataset_id, name, params_json, results_json, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                ds["id"],
                payload.name.strip() or "Saved Scenario",
                json.dumps(payload.params.model_dump()),
                json.dumps(payload.results),
                user["name"],
                utc_now(),
            ),
        )
    return {"id": int(cur.lastrowid), "saved": True}


@app.delete("/api/simulator/snapshots/{snap_id}")
def delete_snapshot(snap_id: int, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        conn.execute("DELETE FROM simulator_snapshots WHERE id = ?", (snap_id,))
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Dataset Management & CSV/Excel Upload
# ---------------------------------------------------------------------------

@app.get("/api/datasets")
def list_datasets(user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        if user["role"] == "admin":
            rows = conn.execute("SELECT * FROM datasets ORDER BY is_active DESC, id DESC").fetchall()
        else:
            rows = conn.execute("SELECT * FROM datasets WHERE is_active = 1 ORDER BY id DESC LIMIT 1").fetchall()
    return {"datasets": [serialize_dataset(r) for r in rows]}


@app.get("/api/datasets/{dataset_id}/records")
def get_dataset_records(
    dataset_id: int,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: dict[str, Any] = Depends(require_admin),
):
    with get_db() as conn:
        ds = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found.")
        rows = conn.execute(
            """
            SELECT student_id, grade, school_id, school_name, region, subject, topic,
                   assessment_name, assessment_date, academic_year, marks_obtained, max_marks, percentage, gender
            FROM assessments
            WHERE dataset_id = ?
            ORDER BY id ASC
            LIMIT ? OFFSET ?
            """,
            (dataset_id, limit, offset),
        ).fetchall()
    return {
        "dataset": serialize_dataset(ds),
        "total": int(ds["row_count"]),
        "offset": offset,
        "limit": limit,
        "records": [dict(r) for r in rows],
    }


@app.get("/api/datasets/{dataset_id}/export")
def export_dataset_csv(dataset_id: int, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        ds = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found.")
        rows = conn.execute(
            """
            SELECT student_id, grade, school_id, school_name, region, subject, topic,
                   assessment_name, assessment_date, academic_year, marks_obtained, max_marks, percentage, gender
            FROM assessments WHERE dataset_id = ? ORDER BY id ASC
            """,
            (dataset_id,),
        ).fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    cols = ["student_id", "grade", "school_id", "school_name", "region", "subject", "topic", "assessment_name", "assessment_date", "academic_year", "marks_obtained", "max_marks", "percentage", "gender"]
    w.writerow(cols)
    for r in rows:
        w.writerow([sanitize_csv_cell(r[c]) if r[c] is not None else "" for c in cols])
    safe_stem = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (ds["name"] or f"dataset_{dataset_id}"))[:48]
    return StreamingResponse(
        io.BytesIO(out.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{safe_stem}.csv"'},
    )


@app.get("/api/datasets/sample-template")
def download_sample_template():
    csv_text = generate_sample_csv_template()
    return StreamingResponse(
        io.BytesIO(csv_text.encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="edulert_sample_template.csv"'},
    )


@app.get("/api/datasets/excel-template")
def download_excel_template():
    """Download a clean multi-sheet .xlsx workbook ready for real school records."""
    xlsx_bytes = generate_excel_template_bytes()
    return StreamingResponse(
        io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="edulert_real_data_template.xlsx"'},
    )


def _update_import_job(
    job_id: str,
    status: str,
    progress_pct: int,
    message: str,
    dataset_id: int | None = None,
    report: dict[str, Any] | None = None,
    error_detail: str = "",
) -> None:
    with get_db() as conn:
        conn.execute(
            """
            UPDATE import_jobs
            SET status = ?, progress_pct = ?, message = ?, dataset_id = COALESCE(?, dataset_id),
                report_json = COALESCE(?, report_json), error_detail = ?, updated_at = ?
            WHERE job_id = ?
            """,
            (
                status,
                progress_pct,
                message,
                dataset_id,
                json.dumps(report) if report is not None else None,
                error_detail[:600],
                utc_now(),
                job_id,
            ),
        )


def _run_auto_upload_job(
    job_id: str,
    archive_path: str,
    filename: str,
    file_sha256: str,
    dataset_name: str,
    description: str,
    sheet_name: str | None,
    drop_duplicates: bool,
    skip_invalid_rows: bool,
    activate: bool,
    allow_duplicate_file: bool,
    user_name: str,
    user_email: str,
    user_role: str,
) -> dict[str, Any]:
    raw_bytes = Path(archive_path).read_bytes()
    try:
        _update_import_job(job_id, "inspecting", 20, f"Inspecting workbook structure for '{filename}'...")
        wb_info = inspect_excel_workbook(raw_bytes, filename)
        chosen_sheet = sheet_name or (wb_info["active_sheet"] if wb_info["is_excel"] else "")
        df = parse_tabular_file(raw_bytes, filename, sheet_name=chosen_sheet if wb_info["is_excel"] else None)
        if df.empty or len(df.columns) == 0:
            raise ValueError("The uploaded sheet contains no data rows or columns.")

        _update_import_job(job_id, "validating", 45, f"Validating {len(df):,} rows and detecting columns...")
        report = validate_dataframe(df)
        report["workbook"] = wb_info
        report["selected_sheet"] = chosen_sheet
        if not report["can_import"]:
            raise ValueError(
                "Could not identify a numeric 'Marks Obtained' column automatically. "
                "Use Manual Preview & Column Mapping to map your columns."
            )

        _update_import_job(job_id, "importing", 70, f"Storing validated records transactionally ({len(df):,} source rows)...")
        with get_db() as conn:
            dataset = ingest_dataframe(
                conn,
                df=df,
                mapping=report["suggested_mapping"],
                dataset_name=dataset_name or Path(filename).stem,
                file_name=filename,
                uploaded_by=user_name,
                description=description,
                drop_duplicates=drop_duplicates,
                skip_invalid_rows=skip_invalid_rows,
                activate=activate,
                file_sha256=file_sha256,
                sheet_name=chosen_sheet,
                sheet_names=wb_info["sheet_names"],
                original_file_path=archive_path,
                provenance="school_upload",
                allow_duplicate_file=allow_duplicate_file,
            )
            log_audit(conn, user_email, user_role, "auto_upload_dataset", "dataset", dataset["id"], f"{filename} ({dataset['row_count']} rows, sheet={chosen_sheet})")

        clear_intelligence_cache()
        _update_import_job(
            job_id,
            "completed",
            100,
            f"Imported {dataset['row_count']:,} records and computed analytics automatically.",
            dataset_id=dataset["id"],
            report={
                "quality_score": report["quality_score"],
                "warnings": report["warnings"],
                "total_rows": report["total_rows"],
                "valid_rows": dataset["row_count"],
                "skipped_rows": dataset["skipped_rows"],
                "duplicate_rows": report["duplicate_rows"],
                "selected_sheet": chosen_sheet,
                "sheet_names": wb_info["sheet_names"],
                "record_summary": dataset.get("record_summary", {}),
            },
        )
        return {"job_id": job_id, "status": "completed", "dataset": dataset, "report": report}
    except Exception as exc:
        logger.warning("Auto-upload job %s failed for %s: %s", job_id, filename, exc)
        _update_import_job(job_id, "failed", 100, "Import failed.", error_detail=str(exc))
        # Remove unused archive copy on failure to keep storage clean
        try:
            Path(archive_path).unlink(missing_ok=True)
        except Exception:
            pass
        raise


@app.post("/api/datasets/auto-upload")
async def auto_upload_dataset(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    dataset_name: str = Form(""),
    description: str = Form(""),
    sheet_name: str = Form(""),
    drop_duplicates: bool = Form(True),
    skip_invalid_rows: bool = Form(True),
    activate: bool = Form(True),
    allow_duplicate_file: bool = Form(False),
    async_mode: bool = Form(False),
    user: dict[str, Any] = Depends(require_admin),
):
    """One-step automatic Excel/CSV upload -> inspect -> validate -> store -> auto-analyze."""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size exceeds the 25 MB limit.")

    filename = Path(file.filename or "upload.xlsx").name
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext not in ("csv", "txt", "xlsx", "xlsm"):
        raise HTTPException(status_code=400, detail="Unsupported file type. Please upload .xlsx, .xlsm, or .csv.")

    file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    job_id = secrets.token_hex(10)
    archive_path = UPLOAD_ARCHIVE_DIR / f"ds_{job_id}_{file_sha256[:12]}.{ext}"
    archive_path.write_bytes(raw_bytes)

    now = utc_now()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO import_jobs (job_id, file_name, file_sha256, sheet_name, status, progress_pct, message, created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'queued', 5, 'Upload received. Starting automatic pipeline...', ?, ?, ?)
            """,
            (job_id, filename, file_sha256, sheet_name, user["name"], now, now),
        )

    # Background processing for explicitly async requests or large files (> 3 MB)
    if async_mode or len(raw_bytes) > 3 * 1024 * 1024:
        def _bg_wrapper():
            try:
                _run_auto_upload_job(
                    job_id, str(archive_path), filename, file_sha256, dataset_name, description,
                    sheet_name or None, drop_duplicates, skip_invalid_rows, activate, allow_duplicate_file,
                    user["name"], user["email"], user["role"],
                )
            except Exception:
                pass
        background_tasks.add_task(_bg_wrapper)
        return {"job_id": job_id, "status": "queued", "message": "Large dataset queued for background inspection, import, and automatic analysis."}

    try:
        return _run_auto_upload_job(
            job_id, str(archive_path), filename, file_sha256, dataset_name, description,
            sheet_name or None, drop_duplicates, skip_invalid_rows, activate, allow_duplicate_file,
            user["name"], user["email"], user["role"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/datasets/jobs")
def list_import_jobs(limit: int = Query(20, ge=1, le=100), user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM import_jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    jobs = []
    for r in rows:
        d = dict(r)
        d["report"] = json.loads(d.pop("report_json") or "{}")
        jobs.append(d)
    return {"jobs": jobs}


@app.get("/api/datasets/jobs/{job_id}")
def get_import_job(job_id: str, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        r = conn.execute("SELECT * FROM import_jobs WHERE job_id = ?", (job_id,)).fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="Import job not found.")
    d = dict(r)
    d["report"] = json.loads(d.pop("report_json") or "{}")
    return d


@app.post("/api/datasets/preview")
async def preview_dataset_upload(
    file: UploadFile = File(...),
    sheet_name: str = Form(""),
    user: dict[str, Any] = Depends(require_admin),
):
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > 25 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size exceeds 25 MB limit.")

    filename = Path(file.filename or "upload.csv").name
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext not in ("csv", "txt", "xlsx", "xlsm"):
        raise HTTPException(status_code=400, detail="Unsupported file type. Please upload a .csv, .xlsx, or .xlsm file.")
    try:
        wb_info = inspect_excel_workbook(raw_bytes, filename)
        chosen_sheet = sheet_name or (wb_info["active_sheet"] if wb_info["is_excel"] else "")
        df = parse_tabular_file(raw_bytes, filename, sheet_name=chosen_sheet if wb_info["is_excel"] else None)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if df.empty or len(df.columns) == 0:
        raise HTTPException(status_code=400, detail="The uploaded file/sheet has no data rows or columns.")

    upload_id = secrets.token_hex(12)
    temp_path = UPLOAD_CACHE_DIR / f"staged_{upload_id}.{ext}"
    temp_path.write_bytes(raw_bytes)

    with get_db() as conn:
        _cleanup_expired(conn)
        conn.execute(
            """
            INSERT INTO staged_uploads (upload_id, file_name, file_path, uploaded_by, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (upload_id, filename, str(temp_path), user["name"], utc_now()),
        )

    report = validate_dataframe(df)
    report["upload_id"] = upload_id
    report["file_name"] = filename
    report["workbook"] = wb_info
    report["selected_sheet"] = chosen_sheet
    return report


@app.post("/api/datasets/revalidate")
def revalidate_upload(payload: RevalidateRequest, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        meta = _get_staged_upload(conn, payload.upload_id)
    if not meta or not Path(meta["file_path"]).exists():
        raise HTTPException(status_code=404, detail="Staged upload expired. Please re-upload the file.")
    raw = Path(meta["file_path"]).read_bytes()
    wb_info = inspect_excel_workbook(raw, meta["file_name"])
    chosen_sheet = payload.sheet_name or (wb_info["active_sheet"] if wb_info["is_excel"] else None)
    df = parse_tabular_file(raw, meta["file_name"], sheet_name=chosen_sheet if wb_info["is_excel"] else None)
    report = validate_dataframe(df, mapping=payload.mapping)
    report["upload_id"] = payload.upload_id
    report["file_name"] = meta["file_name"]
    report["workbook"] = wb_info
    report["selected_sheet"] = chosen_sheet or ""
    return report


@app.post("/api/datasets/commit")
def commit_dataset(payload: CommitDatasetRequest, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        meta = _get_staged_upload(conn, payload.upload_id)
    if not meta or not Path(meta["file_path"]).exists():
        raise HTTPException(status_code=404, detail="Staged upload expired. Please re-upload the file.")

    raw = Path(meta["file_path"]).read_bytes()
    file_sha256 = hashlib.sha256(raw).hexdigest()
    ext = meta["file_name"].lower().rsplit(".", 1)[-1] if "." in meta["file_name"] else "csv"
    archive_path = UPLOAD_ARCHIVE_DIR / f"ds_{payload.upload_id}_{file_sha256[:12]}.{ext}"
    try:
        wb_info = inspect_excel_workbook(raw, meta["file_name"])
        chosen_sheet = payload.sheet_name or (wb_info["active_sheet"] if wb_info["is_excel"] else "")
        df = parse_tabular_file(raw, meta["file_name"], sheet_name=chosen_sheet if wb_info["is_excel"] else None)
        archive_path.write_bytes(raw)
        with get_db() as conn:
            dataset = ingest_dataframe(
                conn,
                df=df,
                mapping=payload.mapping,
                dataset_name=payload.dataset_name,
                file_name=meta["file_name"],
                uploaded_by=user["name"],
                description=payload.description,
                drop_duplicates=payload.drop_duplicates,
                skip_invalid_rows=payload.skip_invalid_rows,
                activate=payload.activate,
                file_sha256=file_sha256,
                sheet_name=chosen_sheet,
                sheet_names=wb_info["sheet_names"],
                original_file_path=str(archive_path),
                provenance="school_upload",
                allow_duplicate_file=payload.allow_duplicate_file,
            )
            conn.execute("DELETE FROM staged_uploads WHERE upload_id = ?", (payload.upload_id,))
            log_audit(conn, user["email"], user["role"], "commit_dataset", "dataset", dataset["id"], f"{meta['file_name']} ({dataset['row_count']} rows)")
    except ValueError as exc:
        archive_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc))

    try:
        Path(meta["file_path"]).unlink(missing_ok=True)
    except Exception:
        pass
    clear_intelligence_cache()
    return {"dataset": dataset}


@app.post("/api/datasets/{dataset_id}/activate")
def activate_dataset(dataset_id: int, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dataset not found.")
        conn.execute("UPDATE datasets SET is_active = 0")
        conn.execute("UPDATE datasets SET is_active = 1 WHERE id = ?", (dataset_id,))
        updated = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        log_audit(conn, user["email"], user["role"], "activate_dataset", "dataset", dataset_id, updated["name"])
    clear_intelligence_cache()
    return {"dataset": serialize_dataset(updated)}


@app.delete("/api/datasets/{dataset_id}")
def delete_dataset(dataset_id: int, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dataset not found.")
        was_active = bool(row["is_active"])
        arch_path = row["original_file_path"] if "original_file_path" in row.keys() else ""
        conn.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))
        log_audit(conn, user["email"], user["role"], "delete_dataset", "dataset", dataset_id, row["name"])
        if was_active:
            fallback = conn.execute("SELECT id FROM datasets ORDER BY id DESC LIMIT 1").fetchone()
            if fallback:
                conn.execute("UPDATE datasets SET is_active = 1 WHERE id = ?", (fallback[0],))
    if arch_path:
        try:
            Path(arch_path).unlink(missing_ok=True)
        except Exception:
            pass
    clear_intelligence_cache()
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Controlled OULAD External Dataset & ML Model Registry (Admin)
# ---------------------------------------------------------------------------

@app.get("/api/ml/registry")
def ml_model_registry(user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        return list_model_registry(conn)


@app.post("/api/ml/oulad/upload")
async def upload_oulad_files(
    files: list[UploadFile] = File(...),
    user: dict[str, Any] = Depends(require_admin),
):
    """Receive downloaded official OULAD CSV files (or a single ZIP) safely into data/oulad/."""
    OULAD_DIR.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    allowed_names = {k.lower(): k for k in REQUIRED_OULAD_FILES.keys()}

    for up in files:
        fname = Path(up.filename or "").name
        raw = await up.read()
        if len(raw) > 150 * 1024 * 1024:
            raise HTTPException(status_code=400, detail=f"File '{fname}' exceeds 150 MB limit.")
        if fname.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                    for member in zf.namelist():
                        base = Path(member).name
                        if base.lower() in allowed_names:
                            dest = OULAD_DIR / allowed_names[base.lower()]
                            with zf.open(member) as src, dest.open("wb") as dst:
                                shutil.copyfileobj(src, dst)
                            saved.append(allowed_names[base.lower()])
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Invalid ZIP archive: {exc}")
        elif fname.lower() in allowed_names:
            dest = OULAD_DIR / allowed_names[fname.lower()]
            dest.write_bytes(raw)
            saved.append(allowed_names[fname.lower()])
        else:
            raise HTTPException(
                status_code=400,
                detail=f"Unexpected file '{fname}'. Expected official OULAD CSV files: {', '.join(REQUIRED_OULAD_FILES.keys())}",
            )

    status = validate_oulad_directory(OULAD_DIR)
    with get_db() as conn:
        log_audit(conn, user["email"], user["role"], "upload_oulad_files", "external_dataset", "oulad", f"Saved: {', '.join(sorted(set(saved)))}")
    return {"saved": sorted(set(saved)), "status": status}


@app.post("/api/ml/oulad/train")
def trigger_oulad_training(
    cutoff_day: int = Query(120, ge=30, le=270),
    user: dict[str, Any] = Depends(require_admin),
):
    """Run controlled OULAD ML training (Logistic Regression, Random Forest, KNN)."""
    try:
        with get_db() as conn:
            res = train_oulad_models(conn, folder=OULAD_DIR, trained_by=user["name"], cutoff_day=cutoff_day)
            log_audit(conn, user["email"], user["role"], "train_oulad_models", "model_registry", res["version"], f"Best: {res['best_model_key']}")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class OuladPredictRequest(BaseModel):
    model_id: int | None = None
    num_of_prev_attempts: float = 0.0
    studied_credits: float = 60.0
    early_assessment_avg: float = 65.0
    early_assessment_min: float = 55.0
    early_assessment_count: float = 2.0
    early_weighted_score: float = 15.0
    avg_submission_delay: float = 0.0
    early_vle_total_clicks: float = 350.0
    early_vle_active_days: float = 20.0
    early_vle_unique_resources: float = 18.0
    registered_early_days: float = 30.0
    imd_band_num: float = 4.0
    edu_level_num: float = 2.0


@app.post("/api/ml/oulad/predict")
def run_oulad_prediction(payload: OuladPredictRequest, user: dict[str, Any] = Depends(require_admin)):
    """Run live risk inference on a real saved OULAD model artifact (separate from school sheets)."""
    features = payload.model_dump(exclude={"model_id"})
    try:
        with get_db() as conn:
            return predict_oulad_profile(conn, features, model_id=payload.model_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/ml/models/{model_id}/activate")
def activate_ml_model(model_id: int, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM model_registry WHERE id = ?", (model_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Model not found.")
        conn.execute("UPDATE model_registry SET is_active = 0 WHERE source_dataset = ?", (row["source_dataset"],))
        conn.execute("UPDATE model_registry SET is_active = 1 WHERE id = ?", (model_id,))
        log_audit(conn, user["email"], user["role"], "activate_ml_model", "model_registry", model_id, row["model_key"])
    return {"activated": True, "model_id": model_id}


@app.get("/api/admin/audit-logs")
def get_audit_logs(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        total = int(conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0])
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
    return {"total": total, "logs": [dict(r) for r in rows]}


# ---------------------------------------------------------------------------
# User Management (Admin)
# ---------------------------------------------------------------------------

@app.get("/api/users")
def list_users(user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY role, name").fetchall()
        counts = dict(
            conn.execute(
                "SELECT teacher_user_id, COUNT(*) FROM teacher_student_assignments GROUP BY teacher_user_id"
            ).fetchall()
        )
    users_out = []
    for r in rows:
        u = serialize_user(r)
        u["assigned_student_count"] = int(counts.get(u["id"], 0))
        users_out.append(u)
    return {"users": users_out}


class TeacherStudentsAssign(BaseModel):
    student_ids: list[str] = Field(default_factory=list)


@app.get("/api/users/{teacher_id}/students")
def get_teacher_student_assignments(teacher_id: int, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        trow = conn.execute("SELECT id, name, email, role FROM users WHERE id = ?", (teacher_id,)).fetchone()
        if not trow:
            raise HTTPException(status_code=404, detail="User not found.")
        if trow["role"] != "teacher":
            raise HTTPException(status_code=400, detail="Student assignments apply only to Teacher accounts.")
        assigned = {
            str(r[0]) for r in conn.execute(
                "SELECT student_id FROM teacher_student_assignments WHERE teacher_user_id = ?",
                (teacher_id,),
            ).fetchall()
        }
        ds = get_active_dataset(conn)
        students = []
        if ds:
            rows = conn.execute(
                """
                SELECT student_id,
                       MAX(COALESCE(student_name, '')) AS student_name,
                       MAX(COALESCE(grade, '')) AS grade,
                       MAX(COALESCE(section, '')) AS section,
                       GROUP_CONCAT(DISTINCT subject) AS subjects,
                       ROUND(AVG(percentage), 1) AS avg_score,
                       COUNT(*) AS records
                FROM assessments
                WHERE dataset_id = ? AND student_id IS NOT NULL AND TRIM(student_id) != ''
                GROUP BY student_id
                ORDER BY student_id
                """,
                (ds["id"],),
            ).fetchall()
            for r in rows:
                sid = str(r["student_id"])
                students.append({
                    "student_id": sid,
                    "student_name": r["student_name"] or "",
                    "grade": r["grade"] or "",
                    "section": r["section"] or "",
                    "subjects": r["subjects"] or "",
                    "avg_score": r["avg_score"],
                    "records": int(r["records"]),
                    "assigned": sid in assigned,
                })
    return {
        "teacher": dict(trow),
        "dataset_name": ds["name"] if ds else None,
        "assigned_count": len(assigned),
        "assigned_ids": sorted(assigned),
        "students": students,
    }


@app.put("/api/users/{teacher_id}/students")
def save_teacher_student_assignments(
    teacher_id: int,
    payload: TeacherStudentsAssign,
    user: dict[str, Any] = Depends(require_admin),
):
    clean_ids = sorted({str(s).strip() for s in payload.student_ids if str(s).strip()})
    now = utc_now()
    with get_db() as conn:
        trow = conn.execute("SELECT id, name, email, role FROM users WHERE id = ?", (teacher_id,)).fetchone()
        if not trow:
            raise HTTPException(status_code=404, detail="User not found.")
        if trow["role"] != "teacher":
            raise HTTPException(status_code=400, detail="Student assignments apply only to Teacher accounts.")
        conn.execute("DELETE FROM teacher_student_assignments WHERE teacher_user_id = ?", (teacher_id,))
        if clean_ids:
            conn.executemany(
                """
                INSERT INTO teacher_student_assignments (teacher_user_id, student_id, assigned_by, created_at)
                VALUES (?, ?, ?, ?)
                """,
                [(teacher_id, sid, user["name"], now) for sid in clean_ids],
            )
        log_audit(conn, user["email"], user["role"], "assign_teacher_students", "user", teacher_id, f"{len(clean_ids)} students assigned to {trow['email']}")
    clear_intelligence_cache()
    return {"saved": True, "teacher_id": teacher_id, "assigned_count": len(clean_ids), "student_ids": clean_ids}


@app.post("/api/users")
def create_user(payload: UserCreate, user: dict[str, Any] = Depends(require_admin)):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if not payload.password or len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters long.")
    with get_db() as conn:
        exists = conn.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email,)).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="A user with this email already exists.")
        cur = conn.execute(
            """
            INSERT INTO users (name, email, password_hash, role, title, school_ids_json, grades_json, subjects_json, region, student_id, is_demo, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                payload.name.strip(),
                email,
                hash_password(payload.password),
                payload.role,
                payload.title.strip(),
                json.dumps(payload.school_ids),
                json.dumps(payload.grades),
                json.dumps(payload.subjects),
                payload.region.strip(),
                payload.student_id.strip(),
                utc_now(),
            ),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
    return serialize_user(row)


@app.patch("/api/users/{user_id}")
def update_user(user_id: int, payload: UserUpdate, user: dict[str, Any] = Depends(require_admin)):
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="User not found.")
        updates: dict[str, Any] = {}
        if payload.name is not None:
            updates["name"] = payload.name.strip()
        if payload.role in ("teacher", "admin", "student"):
            updates["role"] = payload.role
        if payload.title is not None:
            updates["title"] = payload.title.strip()
        if payload.school_ids is not None:
            updates["school_ids_json"] = json.dumps(payload.school_ids)
        if payload.grades is not None:
            updates["grades_json"] = json.dumps(payload.grades)
        if payload.subjects is not None:
            updates["subjects_json"] = json.dumps(payload.subjects)
        if payload.region is not None:
            updates["region"] = payload.region.strip()
        if payload.student_id is not None:
            updates["student_id"] = payload.student_id.strip()
        if updates:
            set_clause = ", ".join(f"{k} = ?" for k in updates)
            conn.execute(f"UPDATE users SET {set_clause} WHERE id = ?", (*updates.values(), user_id))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return serialize_user(row)


@app.delete("/api/users/{user_id}")
def delete_user(user_id: int, user: dict[str, Any] = Depends(require_admin)):
    if user_id == user["id"]:
        raise HTTPException(status_code=400, detail="You cannot delete your own active account.")
    with get_db() as conn:
        row = conn.execute("SELECT email FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="User not found.")
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        log_audit(conn, user["email"], user["role"], "delete_user", "user", user_id, row["email"])
    return {"deleted": True}


# ---------------------------------------------------------------------------
# CSV Exports
# ---------------------------------------------------------------------------

@app.get("/api/export/risk-report")
def export_risk_report(user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            raise HTTPException(status_code=404, detail="No educational dataset has been uploaded yet.")
        df = load_filtered_df(conn, ds["id"], user=user, respect_teacher_scope=(user["role"] == "teacher"))
        risk = compute_risk_profiles(df, ds["schema_flags"])

    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Entity ID", "Label", "Grade", "School", "Region", "Current Avg %", "Predicted Next %", "Trend", "Confidence", "Risk Score", "Risk Level", "Weakest Subject", "Weakest Topic", "Primary Reason"])
    for p in risk["profiles"]:
        w.writerow([
            p["entity_id"], p["label"], p["grade"], p["school_name"], p["region"],
            p["current_avg"], p["predicted_next"], p["trend_label"], p["confidence"],
            p["risk_score"], p["risk_level"], p["weakest_subject"], p["weakest_topic"],
            " | ".join(p["reasons"]),
        ])
    return StreamingResponse(
        io.BytesIO(out.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="edulert_risk_report.csv"'},
    )


@app.get("/api/export/interventions")
def export_interventions(user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if ds:
            sql = "SELECT * FROM interventions WHERE dataset_id = ?"
            params: list[Any] = [ds["id"]]
            if user["role"] == "teacher" and user.get("school_ids"):
                ph = ",".join("?" for _ in user["school_ids"])
                sql += f" AND (school_id IN ({ph}) OR LOWER(assigned_email) = LOWER(?))"
                params.extend(user["school_ids"])
                params.append(user["email"])
            sql += " ORDER BY updated_at DESC"
            rows = conn.execute(sql, params).fetchall()
        else:
            rows = []
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["ID", "Target", "Grade", "School", "Subject", "Topic", "Activity", "Strategy", "Status", "Baseline %", "Follow-up %", "Gain (pts)", "Assigned By", "Follow-up Date", "Notes"])
    for r in rows:
        gain = ""
        if r["baseline_score"] is not None and r["followup_score"] is not None:
            gain = round(float(r["followup_score"]) - float(r["baseline_score"]), 1)
        w.writerow([
            r["id"], r["target_label"], r["grade"], r["school_id"], r["subject"], r["topic"],
            r["activity_title"], r["strategy_type"], r["status"], r["baseline_score"],
            r["followup_score"], gain, r["assigned_by"], r["followup_date"], r["notes"],
        ])
    return StreamingResponse(
        io.BytesIO(out.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="edulert_interventions.csv"'},
    )


@app.get("/api/export/faculty-alerts")
def export_faculty_alerts(user: dict[str, Any] = Depends(require_educator)):
    with get_db() as conn:
        ds = get_active_dataset(conn)
        df = load_filtered_df(conn, ds["id"], user=user, respect_teacher_scope=(user["role"] == "teacher")) if ds else None
        alerts = detect_faculty_training_alerts(df, ds["schema_flags"]) if ds and df is not None else []
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Priority", "Region", "School", "Grade", "Subject", "Topic", "Struggling Count", "Total Learners", "Struggling %", "Average Score %", "Recommended Module"])
    for a in alerts:
        w.writerow([
            a["priority"], a["region"], a["school_name"], a["grade"], a["subject"], a["topic"],
            a["struggling_count"], a["learner_count"], a["struggling_pct"], a["avg_score"], a["recommended_module"],
        ])
    return StreamingResponse(
        io.BytesIO(out.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="edulert_faculty_alerts.csv"'},
    )


# ---------------------------------------------------------------------------
# Class Management (Class 10: 10-A..10-D) & Consolidated Overall Analysis
# ---------------------------------------------------------------------------

@app.get("/api/classes/overview")
def classes_overview(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    section: str = Query("all"),
    subject: str = Query("all"),
    topic: str = Query("all"),
    academic_year: str = Query("all"),
    proficiency_threshold: float = Query(50.0, ge=10.0, le=95.0),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {
        "region": region,
        "school_id": school_id,
        "grade": grade,
        "section": section,
        "subject": subject,
        "topic": topic,
        "academic_year": academic_year,
    }
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {
                "empty": True,
                "no_dataset": True,
                "message": "No educational dataset has been uploaded yet. Upload an Excel or CSV file to begin analysis.",
                "catalog": {
                    "required_class": "Class 10",
                    "required_sections": ["10-A", "10-B", "10-C", "10-D"],
                    "section_cards": [{"section": s, "class_name": "Class 10", "available": False, "record_count": 0, "student_count": 0, "avg_score": None} for s in ("10-A", "10-B", "10-C", "10-D")],
                    "has_class_10": False,
                    "has_section_column": False,
                    "available_grades": [],
                    "available_sections": [],
                    "available_subjects": [],
                },
                "subjects": [],
                "topics": [],
                "students": [],
                "summary": None,
            }
        return compute_class_management_view(
            conn, ds, user, filters=filters, proficiency_threshold=proficiency_threshold
        )


@app.get("/api/analysis/consolidated")
def consolidated_overall_analysis(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    section: str = Query("all"),
    subject: str = Query("all"),
    topic: str = Query("all"),
    academic_year: str = Query("all"),
    proficiency_threshold: float = Query(50.0, ge=10.0, le=95.0),
    at_risk_threshold: float = Query(45.0, ge=5.0, le=90.0),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {
        "region": region,
        "school_id": school_id,
        "grade": grade,
        "section": section,
        "subject": subject,
        "topic": topic,
        "academic_year": academic_year,
    }
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {
                "empty": True,
                "no_dataset": True,
                "message": "No educational dataset has been uploaded yet. Upload an Excel or CSV file to begin analysis.",
                "catalog": {
                    "required_class": "Class 10",
                    "required_sections": ["10-A", "10-B", "10-C", "10-D"],
                    "section_cards": [{"section": s, "class_name": "Class 10", "available": False, "record_count": 0, "student_count": 0, "avg_score": None} for s in ("10-A", "10-B", "10-C", "10-D")],
                    "has_class_10": False,
                    "has_section_column": False,
                    "available_grades": [],
                    "available_sections": [],
                    "available_subjects": [],
                },
            }
        return compute_overall_analysis(
            conn,
            ds,
            user,
            filters=filters,
            proficiency_threshold=proficiency_threshold,
            at_risk_threshold=at_risk_threshold,
        )


# ---------------------------------------------------------------------------
# Teacher Learning-Gap Groups (Slide 4)
# ---------------------------------------------------------------------------

@app.get("/api/teacher/learning-groups")
def teacher_learning_groups(
    region: str = Query("all"),
    school_id: str = Query("all"),
    grade: str = Query("all"),
    section: str = Query("all"),
    subject: str = Query("all"),
    topic: str = Query("all"),
    academic_year: str = Query("all"),
    threshold: float = Query(55.0, ge=25.0, le=80.0),
    user: dict[str, Any] = Depends(require_educator),
):
    filters = {
        "region": region,
        "school_id": school_id,
        "grade": grade,
        "section": section,
        "subject": subject,
        "topic": topic,
        "academic_year": academic_year,
    }
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {"entity_mode": "student", "groups": [], "total_groups": 0, "total_flagged_learners": 0, "no_dataset": True}
        df = load_filtered_df(
            conn,
            ds["id"],
            filters=filters,
            user=user,
            respect_teacher_scope=(user["role"] == "teacher"),
        )
        return compute_learning_gap_groups(df, ds["schema_flags"], proficiency_threshold=threshold)


# ---------------------------------------------------------------------------
# Student Portal Endpoints (Slide 4 — strictly self-scoped)
# ---------------------------------------------------------------------------

class StudentAssistantRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=600)


@app.get("/api/student/overview")
def student_overview(user: dict[str, Any] = Depends(get_current_user)):
    sid = (user.get("student_id") or "").strip()
    if user["role"] != "student":
        raise HTTPException(status_code=403, detail="Student Portal is only for student accounts.")
    if not sid:
        raise HTTPException(status_code=400, detail="No Student ID is linked to this account yet. Ask an administrator to link your ID.")
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {"empty": True, "student_id": sid, "message": "No dataset is currently loaded."}
        return compute_student_portal_overview(conn, ds, sid)


@app.post("/api/student/assistant")
def student_assistant(payload: StudentAssistantRequest, user: dict[str, Any] = Depends(get_current_user)):
    sid = (user.get("student_id") or "").strip()
    if user["role"] != "student" or not sid:
        raise HTTPException(status_code=403, detail="Student access required.")
    with get_db() as conn:
        ds = get_active_dataset(conn)
        if not ds:
            return {"answer": "No assessment dataset is loaded right now.", "tag": "Data Status"}
        overview = compute_student_portal_overview(conn, ds, sid)
    if overview.get("empty"):
        return {"answer": overview["message"], "tag": "Data Status"}

    q = payload.question.lower().strip()
    st = overview["student"]
    focus = overview["focus_topics"]
    subjects = overview["subject_stats"]
    interventions = overview["interventions"]

    if "attendance" in q:
        return {
            "answer": "Attendance records are not included in this dataset, so I cannot report an attendance rate. I never guess or invent missing data.",
            "tag": "Honest Data Check",
        }
    if any(k in q for k in ("other student", "rank", "classmate", "who scored", "friend")):
        return {
            "answer": f"For your privacy and your classmates' privacy, I can only share your own progress ({st['overall_avg']}% average) compared with the anonymous grade average ({st['peer_avg'] if st['peer_avg'] is not None else 'N/A'}%).",
            "tag": "Privacy Notice",
        }
    if any(k in q for k in ("weak", "focus", "improve", "struggl", "gap", "topic", "practice")):
        if not focus:
            return {
                "answer": f"Great work! None of your recorded topics are currently flagged below 62%. Your lowest topic is {st['focus_topic']} ({st['focus_score']}%), which you can keep sharp with light review.",
                "tag": "Actual Data",
            }
        lines = [f"- **{t['topic']}** ({t['subject']}): {t['avg_score']}% — try: {t['practice_tips'][0]}" for t in focus[:3]]
        return {
            "answer": "Here are the top topics to focus on next (based strictly on your recorded marks):\n" + "\n".join(lines),
            "tag": "Personal Focus Guide",
        }
    if any(k in q for k in ("strong", "best", "good")):
        top = subjects[-1] if subjects else None
        msg = f"Your strongest subject right now is **{top['subject']}** at **{top['avg_score']}%** across {top['assessments']} recorded assessments. Keep building on that momentum!" if top else "No subject records found yet."
        return {"answer": msg, "tag": "Actual Data"}
    if any(k in q for k in ("trend", "progress", "predict", "next", "forecast")):
        delta_txt = f"up {st['recent_delta']} pts" if st["recent_delta"] > 0 else (f"down {abs(st['recent_delta'])} pts" if st["recent_delta"] < 0 else "steady")
        return {
            "answer": f"Your overall average is **{st['overall_avg']}%** ({delta_txt} from your first recorded assessment). Our simple trend estimate for your next assessment is **{st['predicted_next']}%** (confidence: {st['confidence']}). Small daily practice on **{st['focus_topic']}** can lift this further!",
            "tag": "Actual Data + Estimate",
        }
    if any(k in q for k in ("plan", "support", "activity", "homework", "intervention", "teacher")):
        if not interventions:
            top_tip = focus[0]["practice_tips"][0] if focus else "Review your latest assessment mistakes and try 5 short practice questions."
            return {
                "answer": f"No formal support plan is logged for you yet. In the meantime, a great starting step is: **{top_tip}**",
                "tag": "Suggested Practice",
            }
        lines = [f"- **{i['activity_title']}** ({i['topic'] or i['subject']}) — Status: {i['status'].replace('_', ' ').title()}" for i in interventions[:4]]
        return {
            "answer": "Here are the support activities shared for you:\n" + "\n".join(lines),
            "tag": "Your Support Plan",
        }

    return {
        "answer": (
            f"Hi! You currently average **{st['overall_avg']}%** across **{st['total_assessments']}** assessments "
            f"(grade average: {st['peer_avg'] if st['peer_avg'] is not None else 'N/A'}%). "
            f"Your strongest subject is **{st['strongest_subject']}** ({st['strongest_score']}%) and your best next focus topic is **{st['focus_topic']}** ({st['focus_score']}%). "
            "Ask me about *weak topics*, *practice tips*, *my trend*, *strongest subject*, or *my support plan*."
        ),
        "tag": "Actual Data",
    }
