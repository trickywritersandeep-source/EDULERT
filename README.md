# EDULERT — Education + Alert

**Tagline:** *Predict Early. Identify Gaps. Improve Learning.*

EDULERT is a production-ready educational analytics and early-warning platform powered by genuine uploaded Excel/CSV records, organised around **Class → Section → Subject → Topic → Overall Analysis** with strict role-based security and zero fabricated data.

---

## Quick Start (Production Mode — No Demo Data)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Launch EDULERT (serves both REST API and frontend)
python run.py
```

Open **http://127.0.0.1:8000**:
1. Complete the **Create Administrator Account** screen (locks permanently with `403` once any account exists).
2. Go to **Dataset Management** → click **Download Blank Excel (.xlsx)** (or upload your own `.xlsx` / `.xlsm` / `.csv` file).
3. EDULERT automatically inspects sheets, detects columns, validates marks, stores records transactionally, computes Class/Section/Subject/Topic/Overall analytics snapshots, and opens your live dashboards.

> **Empty-State Honesty:** EDULERT starts with `0` users and `0` assessment rows. Missing attendance, student IDs, topics, or gender fields are **never** fabricated.

---

## Real OULAD ML Benchmark (`v20261222_32593`)

Trained on the official 7-file **Open University Learning Analytics Dataset (OULAD)** (`CC BY 4.0`, `32,593` enrollments, `10,655,280` VLE clickstream rows, `0` foreign-key orphans), using a **student-grouped 70/15/15 split** and **early observation window `date <= 120`** (final exams & `date_unregistration` excluded; medians fit strictly on training split):

| Model | Unseen Test Accuracy | Precision | Recall | F1-Score | ROC-AUC | Confusion Matrix (`TN/FP/FN/TP`) |
|---|---:|---:|---:|---:|---:|---|
| **Random Forest** *(Active Benchmark)* | **0.8483** | **0.9041** | **0.7976** | **0.8475** | **0.9222** | `2072 / 217 / 519 / 2045` |
| **K-Nearest Neighbors (`k=11`)** | **0.8337** | **0.8753** | **0.7991** | **0.8355** | **0.9047** | `1997 / 292 / 515 / 2049` |
| **Logistic Regression** | **0.8055** | **0.8269** | **0.7991** | **0.8128** | **0.8929** | `1860 / 429 / 515 / 2049` |

Artifacts (safe JSON, zero pickle) and evaluation report live under `models/`. Re-run anytime via:
```bash
python scripts/train_oulad.py data/oulad 120
```

> **Domain Disclaimer:** OULAD represents UK online higher education — **not** validated for Indian K-12 school students. It is kept strictly separate from school `assessments` and exposed for benchmarking & live inference in **Admin → Dataset Management → OULAD ML Registry**.

---

## Core Modules & Navigation
- **Overall Analysis**: Average student performance, student-wise weekly reports (honest cadence detection), weakest topic ranking, early-warning status, data completeness monitoring (including `Section`), and interactive 3-mode heatmap (`Subject × Topic`, `Class × Subject`, `Students × Topics`).
- **Class Management**: Class 10 (`10-A`, `10-B`, `10-C`, `10-D`) and any uploaded class/section structure, subject selector, topic-wise breakdown, and student roster.
- **Gap-Based Groups**, **Students & Histories**, **Predictive & Why-Risk AI**, **Early Warnings**, **Score Forecasts**, **Improvement Tracker**, **Plans & Remarks Log**, **AI Assistant**.
- **Admin**: **Regions & Schools**, **Faculty Training Signal**, **What-If Simulator**, **Dataset Management** (auto-upload pipeline, job history, OULAD ML Registry + live predictor), and **User Management** (`admin`, `teacher`, `student`).
- **Student Portal**: Self-scoped dashboard, topics to practice, support plan, and study helper.

---

## Security & Production Deployment

- **Auth & RBAC**: PBKDF2-SHA256 salted hashes, expiring SQLite sessions, reverse-proxy-aware failed-login rate limiting (`EDULERT_TRUST_PROXY=true` only behind a trusted proxy; default `8` attempts / 5 min), strict `require_admin` / `require_educator` / student isolation.
- **Hardening**: Security headers (`nosniff`, `DENY`, `same-origin`, `Permissions-Policy`), restricted CORS, upload magic-byte & size limits (`25 MB` school / `150 MB` OULAD), CSV formula-injection neutralization, private `uploads/archive/` storage, audit logs (`audit_logs`), and safe global error handling (`logs/edulert.log`).
- **Docker / Render**: Single-service container (`--workers 1` required for SQLite consistency). Set `EDULERT_DATA_DIR=/data`, `EDULERT_DB_PATH=/data/edulert.db`, and update `EDULERT_ALLOWED_ORIGINS` in [render.yaml](render.yaml) to your live HTTPS domain. For multi-worker / high-concurrency institutional scale, migrate to PostgreSQL + Redis/DB rate limiting.
- **Automated Backups**:
  ```bash
  python scripts/backup_db.py /data/backups --keep 14
  # Daily cron example (02:00 UTC):
  # 0 2 * * * EDULERT_DB_PATH=/data/edulert.db python /app/scripts/backup_db.py /data/backups --keep 14
  ```
- **Environment Variables**: See [.env.example](.env.example). Optional backend-only `OPENAI_API_KEY` or `GEMINI_API_KEY` enable external LLM phrasing in the AI Assistant.
