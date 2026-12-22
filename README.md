# EDULERT — Education + Alert

**Tagline:** *Predict Early. Identify Gaps. Improve Learning.*

EDULERT is a full-stack, AI-assisted educational analytics and early-warning platform helping teachers and educational administrators identify learning difficulties early, understand plain-language evidence behind poor performance, plan targeted interventions, track observed improvement, and simulate policy decisions.

> **Data Honesty Note:** The built-in 3-year dataset is clearly labeled **`DEMO DATA`** for prototyping and hackathon judging. It is **not** actual ACSEL data. Missing student IDs, gender values, and attendance records are **never** fabricated.

---

## Quick Start & Deployment

### Local Development
```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Launch EDULERT (serves both REST API and frontend)
python run.py
```

Open **http://127.0.0.1:8000** in your browser.

### Production Deployment (Docker / Render / Railway)
- **Single-service container**: `Dockerfile` packages FastAPI + frontend + bundled Chart.js (`--workers 1` for SQLite consistency).
- **Render**: Connect this GitHub repo to Render using the included `render.yaml` Blueprint (mounts a 1 GB persistent disk at `/data` and sets `EDULERT_DB_PATH=/data/edulert.db`). Update `EDULERT_ALLOWED_ORIGINS` to your live `https://` URL.
- **Railway / Fly.io**: Deploy via `Dockerfile`, attach a persistent volume at `/data`, and set `EDULERT_DB_PATH=/data/edulert.db` + `EDULERT_ALLOWED_ORIGINS=https://<your-domain>`.
- **SQLite Backup**: Run `python scripts/backup_db.py` (or pass a target directory like `/data/backups`) to create a safe online backup snapshot.
- **Environment Template**: Copy `.env.example` to `.env` for local overrides (`.env` and `*.db` are excluded via `.gitignore`).

### Optional Environment Variables
| Variable | Purpose | Default |
|----------|---------|---------|
| `EDULERT_DB_PATH` | SQLite database file path | `./edulert.db` |
| `EDULERT_ALLOWED_ORIGINS` | Comma-separated CORS allow-list | `http://127.0.0.1:8000,http://localhost:8000` |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | Optional backend-only OpenAI key for AI Assistant phrasing | Unset (local grounded engine active) |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Optional backend-only Gemini key for AI Assistant phrasing | Unset (local grounded engine active) |

---

## Demo Login Accounts

Click **Explore as Teacher** or **Explore as Administrator** on the login page, or sign in manually:

| Role | Name | Email | Password | Access Scope |
|------|------|-------|----------|--------------|
| **Teacher** | Ms. Priya Sharma | `teacher@edulert.demo` | `edulert123` | SCH-101 & SCH-102 · Grades 6–7 · Math, Science, English |
| **Teacher** | Mr. David Chen | `david.chen@edulert.demo` | `edulert123` | SCH-103 & SCH-104 · Grades 8–9 · Science, CS, Math |
| **Administrator** | Dr. Ananya Rao | `admin@edulert.demo` | `edulert123` | All regions, schools, datasets, users & What-If Simulator |

To restore a clean demonstration environment after testing, sign in as Administrator → **Dataset Management** → **Reset Demo Data** (preserves any custom uploaded datasets and custom user accounts).

---

## Complete Feature Suite (Phases 1–7)

- **Role-Based Auth & Security**: PBKDF2-SHA256 salted password hashing, 7-day expiring SQLite sessions, failed-login rate limiting (`429`), strict teacher class scoping & ownership checks (`403`), security headers (`nosniff`, `DENY`, `same-origin`, `Permissions-Policy`), restricted CORS, upload magic-byte & null-byte validation, and zero secrets exposed to the frontend.
- **Flexible Dataset Management**: Upload `.csv` / `.xlsx` / `.xlsm`, download sample CSV template, preview records, check missing values, header hygiene, data types (`numeric`, `mixed (numeric)`, `date`, `mixed (date)`, `text`), exact & logical key duplicates, inspect stored records, view saved Quality Reports, export cleaned CSV, and switch between `DEMO DATA` and `UPLOADED DATA`.
- **Learning Gap Radar**: Critical / High / Medium / Low competency severity classification, Grade × Weakest Competencies & Region × Subject heatmaps, mixed `max_marks` normalization warnings, and automatic learner vs. record counting.
- **Performance Analytics**: Grade, subject, school, region, and assessment comparisons with global filters (including `Assessment`) and improving vs. declining trend highlights.
- **Predictive Risk Lab & Why-Risk AI**: Zero-leakage entity-holdout **Logistic Regression** & **Random Forest** (pure NumPy engine, avoiding blocked C-extension DLLs) with real measured Accuracy, Precision, Recall, F1, ROC-AUC, Confusion Matrix, and Feature Importances — plus automatic transparent **Rule-Based Baseline** fallback whenever historical labels are insufficient.
- **Smart Intervention Planner & Supportive Faculty Alerts**: Analytics-linked recommendations with priority levels, affected learners, instructional templates (revision materials, practice exercises, extra sessions), accept/reject/restore/edit/custom CRUD, and respectful, non-blaming faculty support alerts.
- **Learning Improvement Tracker**: Baseline vs. follow-up comparison in both **percentage points** and **raw marks** (with scale-mismatch guard), Competency × Grade progress heatmap, follow-up CSV/XLSX bulk upload & template, and explicit non-causal framing.
- **What-If Education Simulator**: Interactive policy levers (sessions, resources, remedial coverage, faculty training, check-ins), competency scope, **editable assumption ceilings**, saved scenario snapshots, and `HYPOTHETICAL ESTIMATE` labeling.
- **AI Educational Assistant**: Evidence-grounded interactive chatbot with inline Chart.js visualizations, role-scoped access, suggested prompts, persistent per-user chat history, honest missing-data refusals (e.g., attendance), Clear Chat, and optional backend-only external LLM integration.

---

## 5-Minute Hackathon Demo Script

1. **Login Screen**: Show the split-screen design and click **Explore as Teacher**.
2. **Teacher Overview & Student Drawer**: Highlight the `DEMO DATA` badge, KPIs, trend chart, and click **`STU-0033`** to display the longitudinal forecast line, real Grade 6 peer comparison, Topic Mastery, Logged Interventions, and live Remark form.
3. **Learning Gap Radar & Predictive Risk Lab**: Filter to `SCH-102 · Grade 7` to reveal `Linear Equations`, then open **Predictive Risk Lab** to show live zero-leakage **Random Forest vs. Logistic Regression** holdout metrics + structured **Why-Risk** evidence tags.
4. **Smart Intervention Planner & Tracker**: Accept a recommendation into Pending Plans, open **Improvement Tracker** to show observed before-and-after gains (`+17.7 pts` avg) with the non-causal note.
5. **AI Assistant (Honesty Check)**: Ask *"What is the attendance rate in my class?"* (honest refusal), then *"Which topics need immediate attention?"* (exact data + inline chart).
6. **Switch to Admin View**: Open **Faculty Training Alerts** (non-blaming wording), **What-If Simulator** (tweak sliders + open *Edit Hypothetical Effect Assumptions*), and **Dataset Management** → upload `sample_uploads/edulert_messy_group_sample.csv` to demonstrate live validation, mixed-scale detection, and automatic **Group-Level Mode** adaptation!
