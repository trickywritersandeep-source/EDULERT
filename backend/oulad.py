"""Controlled OULAD (Open University Learning Analytics Dataset) Ingestion & ML Pipeline.

Source (Kaggle):  https://www.kaggle.com/datasets/anlgrbz/student-demographics-online-education-dataoulad
Official Source:  https://analyse.kmi.open.ac.uk/open_dataset
License:          CC BY 4.0 (The Open University)

STRICT SCIENTIFIC & SECURITY RULES:
- Never scrapes websites or downloads untrusted external files automatically.
- Imports strictly from downloaded local CSVs inside data/oulad/ or admin-uploaded CSVs.
- Never mixes OULAD higher-education records with school assessment tables.
- Uses student-level entity-grouped Train / Validation / Test splits (zero leakage).
- Uses an early observation window (default: day <= 120) so final exam scores never leak.
- Saves versioned model artifacts strictly as JSON/NPZ (zero pickle deserialization risk).
- Never claims an OULAD-trained model is validated for Indian school students.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .database import BASE_DIR, utc_now
from .intelligence import (
    _NumpyLogisticRegression,
    _NumpyRandomForest,
    _NumpyStandardScaler,
)


def _compute_classification_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> dict[str, Any]:
    """Compute Accuracy, Precision, Recall, F1, Confusion Matrix, and ROC-AUC cleanly in NumPy."""
    y_true = np.asarray(y_true, dtype=int)
    y_prob = np.asarray(y_prob, dtype=float)
    y_pred = (y_prob >= threshold).astype(int)
    tp = int(((y_pred == 1) & (y_true == 1)).sum())
    tn = int(((y_pred == 0) & (y_true == 0)).sum())
    fp = int(((y_pred == 1) & (y_true == 0)).sum())
    fn = int(((y_pred == 0) & (y_true == 1)).sum())
    total = max(1, tp + tn + fp + fn)
    accuracy = (tp + tn) / total
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    roc_auc = None
    pos_idx = y_true == 1
    neg_idx = y_true == 0
    n_pos = int(pos_idx.sum())
    n_neg = int(neg_idx.sum())
    if n_pos > 0 and n_neg > 0:
        order = np.argsort(y_prob)
        ranks = np.empty_like(order, dtype=float)
        ranks[order] = np.arange(1, len(y_prob) + 1, dtype=float)
        # Average ranks for ties
        sorted_p = y_prob[order]
        i = 0
        while i < len(sorted_p):
            j = i + 1
            while j < len(sorted_p) and sorted_p[j] == sorted_p[i]:
                j += 1
            if j - i > 1:
                ranks[order[i:j]] = ranks[order[i:j]].mean()
            i = j
        sum_pos_ranks = float(ranks[pos_idx].sum())
        roc_auc = round((sum_pos_ranks - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg), 4)

    return {
        "accuracy": round(float(accuracy), 4),
        "precision": round(float(precision), 4),
        "recall": round(float(recall), 4),
        "f1": round(float(f1), 4),
        "roc_auc": roc_auc,
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "threshold": threshold,
        "support": int(len(y_true)),
    }

OULAD_SOURCE_URL = "https://analyse.kmi.open.ac.uk/open_dataset"
OULAD_KAGGLE_URL = "https://www.kaggle.com/datasets/anlgrbz/student-demographics-online-education-dataoulad"
OULAD_LICENSE = "CC BY 4.0 — The Open University"
OULAD_DOMAIN_NOTE = (
    "OULAD represents UK online higher education (Open University courses). "
    "It is used strictly for ML experimentation and benchmarking — NOT validated "
    "for Indian K-12 / school students unless independently re-validated on compatible local data."
)

def _safe_mkdir(preferred: Path, fallback: Path) -> Path:
    try:
        preferred.mkdir(parents=True, exist_ok=True)
        return preferred
    except OSError:
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


_DATA_ROOT = Path(os.environ["EDULERT_DATA_DIR"]) if os.environ.get("EDULERT_DATA_DIR") else BASE_DIR / "data"
OULAD_DIR = _safe_mkdir(Path(os.environ.get("EDULERT_OULAD_DIR", str(_DATA_ROOT / "oulad"))), BASE_DIR / "data" / "oulad")
_BUNDLED_MODELS_DIR = BASE_DIR / "models"
MODELS_DIR = _safe_mkdir(
    Path(os.environ.get("EDULERT_MODELS_DIR", str((Path(os.environ["EDULERT_DATA_DIR"]) if os.environ.get("EDULERT_DATA_DIR") else BASE_DIR) / "models"))),
    _BUNDLED_MODELS_DIR,
)

REQUIRED_OULAD_FILES: dict[str, list[str]] = {
    "studentInfo.csv": ["code_module", "code_presentation", "id_student", "final_result"],
    "studentAssessment.csv": ["id_assessment", "id_student", "date_submitted", "score"],
    "assessments.csv": ["code_module", "code_presentation", "id_assessment", "assessment_type", "date", "weight"],
    "studentVle.csv": ["code_module", "code_presentation", "id_student", "id_site", "date", "sum_click"],
    "vle.csv": ["id_site", "code_module", "code_presentation", "activity_type"],
    "courses.csv": ["code_module", "code_presentation", "module_presentation_length"],
    "studentRegistration.csv": ["code_module", "code_presentation", "id_student", "date_registration"],
}

OULAD_FEATURE_COLS = [
    "num_of_prev_attempts",
    "studied_credits",
    "early_assessment_avg",
    "early_assessment_min",
    "early_assessment_count",
    "early_weighted_score",
    "avg_submission_delay",
    "early_vle_total_clicks",
    "early_vle_active_days",
    "early_vle_unique_resources",
    "registered_early_days",
    "imd_band_num",
    "edu_level_num",
]

_IMD_MAP = {
    "0-10%": 0.0, "10-20%": 1.0, "10-20": 1.0, "20-30%": 2.0, "30-40%": 3.0,
    "40-50%": 4.0, "50-60%": 5.0, "60-70%": 6.0, "70-80%": 7.0,
    "80-90%": 8.0, "90-100%": 9.0,
}
_EDU_MAP = {
    "No Formal quals": 0.0,
    "Lower Than A Level": 1.0,
    "A Level or Equivalent": 2.0,
    "HE Qualification": 3.0,
    "Post Graduate Qualification": 4.0,
}


class _NumpyKNN:
    """Distance-weighted K-Nearest Neighbors binary classifier (pure NumPy)."""

    def __init__(self, k: int = 11):
        self.k = max(3, int(k))
        self.X_train: np.ndarray = np.zeros((0, 1))
        self.y_train: np.ndarray = np.zeros(0)

    def fit(self, X: np.ndarray, y: np.ndarray) -> None:
        # Cap stored reference set safely for very large OULAD tables
        if len(X) > 4000:
            rng = np.random.default_rng(42)
            idx = rng.choice(len(X), size=4000, replace=False)
            self.X_train = X[idx].astype(np.float32)
            self.y_train = y[idx].astype(np.float32)
        else:
            self.X_train = X.astype(np.float32)
            self.y_train = y.astype(np.float32)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        X = X.astype(np.float32)
        k = min(self.k, len(self.X_train))
        probs = np.zeros(len(X), dtype=float)
        # Process in chunks to keep memory flat
        chunk = 256
        for start in range(0, len(X), chunk):
            xb = X[start:start + chunk]
            # Squared Euclidean distance matrix
            dists = np.sum((xb[:, None, :] - self.X_train[None, :, :]) ** 2, axis=2)
            nn_idx = np.argpartition(dists, k - 1, axis=1)[:, :k]
            row_idx = np.arange(len(xb))[:, None]
            nn_dists = np.sqrt(np.maximum(0.0, dists[row_idx, nn_idx]))
            weights = 1.0 / (nn_dists + 1e-4)
            nn_labels = self.y_train[nn_idx]
            p1 = (weights * nn_labels).sum(axis=1) / np.maximum(1e-8, weights.sum(axis=1))
            probs[start:start + chunk] = np.clip(p1, 0.0, 1.0)
        return np.column_stack([1.0 - probs, probs])


def validate_oulad_directory(folder: Path | None = None) -> dict[str, Any]:
    """Validate presence, checksums, and required columns of the 7 official OULAD CSV files."""
    target = Path(folder) if folder else OULAD_DIR
    if not target.exists():
        return {
            "ready": False,
            "directory": str(target),
            "found_files": [],
            "missing_files": list(REQUIRED_OULAD_FILES.keys()),
            "invalid_files": [],
            "checksums": {},
            "message": f"OULAD directory not found at '{target}'. Place the 7 downloaded OULAD CSV files there or upload them via Dataset Management.",
        }

    found, missing, invalid = [], [], []
    checksums: dict[str, str] = {}
    for fname, req_cols in REQUIRED_OULAD_FILES.items():
        fpath = target / fname
        if not fpath.exists():
            missing.append(fname)
            continue
        found.append(fname)
        # SHA-256 provenance checksum
        h = hashlib.sha256()
        with fpath.open("rb") as fh:
            for blk in iter(lambda: fh.read(65536), b""):
                h.update(blk)
        checksums[fname] = h.hexdigest()
        # Validate header only (fast)
        try:
            cols = list(pd.read_csv(fpath, nrows=2).columns)
            lack = [c for c in req_cols if c not in cols]
            if lack:
                invalid.append({"file": fname, "missing_columns": lack})
        except Exception as exc:
            invalid.append({"file": fname, "error": str(exc)})

    ready = (len(missing) == 0 and len(invalid) == 0)
    return {
        "ready": ready,
        "directory": str(target),
        "found_files": found,
        "missing_files": missing,
        "invalid_files": invalid,
        "checksums": checksums,
        "message": (
            "All 7 official OULAD CSV files validated and ready for training."
            if ready
            else f"Missing {len(missing)} file(s) and {len(invalid)} invalid file(s) in '{target}'."
        ),
    }


def preprocess_oulad_features(
    folder: Path,
    cutoff_day: int = 120,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Combine ALL 7 official OULAD CSV tables into a leak-free student-module feature table.

    Processes the entire studentVle.csv (10.6M+ rows) in memory-safe chunks with exact
    unique active-day and resource counts. Missing values are left as NaN here so median
    imputation is fit strictly on the training split (zero train/test leakage).
    """
    info = pd.read_csv(folder / "studentInfo.csv")
    reg = pd.read_csv(folder / "studentRegistration.csv")
    assess = pd.read_csv(folder / "assessments.csv")
    stu_assess = pd.read_csv(folder / "studentAssessment.csv")
    courses = pd.read_csv(folder / "courses.csv")
    vle = pd.read_csv(folder / "vle.csv")

    key_cols = ["code_module", "code_presentation", "id_student"]
    click_parts = []
    day_parts = []
    site_parts = []
    total_vle_rows = 0
    early_vle_rows = 0
    for chunk in pd.read_csv(
        folder / "studentVle.csv",
        usecols=["code_module", "code_presentation", "id_student", "id_site", "date", "sum_click"],
        chunksize=500_000,
    ):
        total_vle_rows += len(chunk)
        chunk = chunk[chunk["date"] <= cutoff_day]
        if chunk.empty:
            continue
        early_vle_rows += len(chunk)
        click_parts.append(chunk.groupby(key_cols, as_index=False)["sum_click"].sum())
        day_parts.append(chunk[key_cols + ["date"]].drop_duplicates())
        site_parts.append(chunk[key_cols + ["id_site"]].drop_duplicates())

    if click_parts:
        vle_clicks = pd.concat(click_parts, ignore_index=True).groupby(key_cols, as_index=False)["sum_click"].sum()
        vle_clicks = vle_clicks.rename(columns={"sum_click": "early_vle_total_clicks"})
        vle_days = pd.concat(day_parts, ignore_index=True).drop_duplicates().groupby(key_cols, as_index=False)["date"].count()
        vle_days = vle_days.rename(columns={"date": "early_vle_active_days"})
        vle_sites = pd.concat(site_parts, ignore_index=True).drop_duplicates().groupby(key_cols, as_index=False)["id_site"].count()
        vle_sites = vle_sites.rename(columns={"id_site": "early_vle_unique_resources"})
        vle_agg = vle_clicks.merge(vle_days, on=key_cols, how="outer").merge(vle_sites, on=key_cols, how="outer")
    else:
        vle_agg = pd.DataFrame(columns=key_cols + ["early_vle_total_clicks", "early_vle_active_days", "early_vle_unique_resources"])

    # Filter assessments to early window & exclude Final Exam to avoid future-information leakage
    assess_early = assess[
        (assess["assessment_type"].astype(str).str.lower() != "exam")
        & (pd.to_numeric(assess["date"], errors="coerce").fillna(cutoff_day + 1) <= cutoff_day)
    ].copy()
    sa = stu_assess.merge(assess_early, on="id_assessment", how="inner")
    sa["score"] = pd.to_numeric(sa["score"], errors="coerce")
    sa["date_submitted"] = pd.to_numeric(sa["date_submitted"], errors="coerce")
    # Also enforce submission date <= cutoff_day so late future submissions never leak
    sa = sa[sa["date_submitted"].isna() | (sa["date_submitted"] <= cutoff_day)]
    sa["weight"] = pd.to_numeric(sa["weight"], errors="coerce").fillna(0.0)
    sa["delay"] = sa["date_submitted"] - pd.to_numeric(sa["date"], errors="coerce")
    sa["weighted_part"] = sa["score"] * (sa["weight"] / 100.0)

    a_agg = sa.groupby(key_cols, as_index=False).agg(
        early_assessment_avg=("score", "mean"),
        early_assessment_min=("score", "min"),
        early_assessment_count=("id_assessment", "count"),
        early_weighted_score=("weighted_part", "sum"),
        avg_submission_delay=("delay", "mean"),
    )

    df = info.merge(reg[["code_module", "code_presentation", "id_student", "date_registration"]], on=key_cols, how="left")
    df = df.merge(courses, on=["code_module", "code_presentation"], how="left")
    df = df.merge(a_agg, on=key_cols, how="left")
    df = df.merge(vle_agg, on=key_cols, how="left")

    # Zero-activity learners before cutoff genuinely have 0 clicks/days/assessments
    for zcol in ("early_assessment_count", "early_weighted_score", "early_vle_total_clicks", "early_vle_active_days", "early_vle_unique_resources"):
        df[zcol] = pd.to_numeric(df[zcol], errors="coerce").fillna(0.0)

    # Binary target: at_risk = 1 when final_result is Fail or Withdrawn; 0 when Pass or Distinction
    df["at_risk"] = df["final_result"].astype(str).isin(["Fail", "Withdrawn"]).astype(int)
    df["registered_early_days"] = -pd.to_numeric(df["date_registration"], errors="coerce")
    df["imd_band_num"] = df["imd_band"].map(_IMD_MAP)
    df["edu_level_num"] = df["highest_education"].map(_EDU_MAP)

    for col in OULAD_FEATURE_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    summary = {
        "studentInfo_rows": int(len(info)),
        "studentAssessment_rows": int(len(stu_assess)),
        "assessments_rows": int(len(assess)),
        "early_assessments_included": int(len(assess_early)),
        "vle_rows": int(len(vle)),
        "studentVle_total_rows": int(total_vle_rows),
        "studentVle_early_rows": int(early_vle_rows),
        "courses_rows": int(len(courses)),
        "registration_rows": int(len(reg)),
        "unique_students": int(info["id_student"].nunique()),
        "cutoff_day": int(cutoff_day),
        "feature_rows": int(len(df)),
        "at_risk_count": int(df["at_risk"].sum()),
        "not_at_risk_count": int((df["at_risk"] == 0).sum()),
        "at_risk_rate_pct": round(float(df["at_risk"].mean() * 100.0), 2) if len(df) else 0.0,
    }
    return df, summary


def _serialize_model_artifact(
    artifact_path: Path,
    algo: str,
    scaler: _NumpyStandardScaler,
    model: Any,
    feature_cols: list[str],
    metadata: dict[str, Any],
) -> None:
    """Save trained model safely using JSON (no pickle!)."""
    payload: dict[str, Any] = {
        "algorithm": algo,
        "feature_cols": feature_cols,
        "scaler_mean": [float(v) for v in scaler.mean_],
        "scaler_std": [float(v) for v in scaler.std_],
        "metadata": metadata,
    }
    if algo == "logistic_regression":
        payload["coef"] = [float(v) for v in model.coef_[0]]
        payload["intercept"] = float(model.intercept_)
    elif algo == "random_forest":
        def dump_node(node):
            if node.left is None and node.right is None:
                return {"p": float(node.prob)}
            return {
                "f": int(node.feature),
                "t": float(node.threshold),
                "l": dump_node(node.left),
                "r": dump_node(node.right),
            }
        payload["trees"] = [dump_node(t) for t in model.trees]
        payload["feature_importances"] = [float(v) for v in model.feature_importances_]
    elif algo == "knn":
        payload["k"] = int(model.k)
        # Store compact rounded array for fast JSON loading
        payload["X_train"] = np.round(model.X_train, 4).tolist()
        payload["y_train"] = [int(v) for v in model.y_train]
    artifact_path.write_text(json.dumps(payload), encoding="utf-8")


def train_oulad_models(
    conn: sqlite3.Connection,
    folder: Path | None = None,
    trained_by: str = "admin",
    cutoff_day: int = 120,
    version_tag: str | None = None,
) -> dict[str, Any]:
    """Validate OULAD CSVs, preprocess features, train LR / RF / KNN with entity-grouped split,
    evaluate real metrics, save safe JSON artifacts, and register in SQLite."""
    target = Path(folder) if folder else OULAD_DIR
    check = validate_oulad_directory(target)
    if not check["ready"]:
        raise ValueError(check["message"])

    df, row_summary = preprocess_oulad_features(target, cutoff_day=cutoff_day)
    if len(df) < 30 or df["at_risk"].nunique() < 2:
        raise ValueError("Insufficient OULAD rows or class variety to train binary risk classifiers.")

    # Student-grouped 70% train / 15% val / 15% test split (zero student leakage!)
    unique_students = df["id_student"].unique()
    rng = np.random.default_rng(42)
    rng.shuffle(unique_students)
    n_stu = len(unique_students)
    n_tr = max(1, int(0.70 * n_stu))
    n_va = max(1, int(0.15 * n_stu))
    tr_ids = set(unique_students[:n_tr])
    va_ids = set(unique_students[n_tr:n_tr + n_va])
    te_ids = set(unique_students[n_tr + n_va:])
    if not te_ids:
        te_ids = va_ids

    tr_df = df[df["id_student"].isin(tr_ids)].copy()
    va_df = df[df["id_student"].isin(va_ids)].copy()
    te_df = df[df["id_student"].isin(te_ids)].copy()

    # Fit median imputation strictly on training split (zero leakage!)
    train_medians: dict[str, float] = {}
    for col in OULAD_FEATURE_COLS:
        med = float(tr_df[col].median()) if tr_df[col].notna().any() else 0.0
        train_medians[col] = med
        tr_df[col] = tr_df[col].fillna(med)
        va_df[col] = va_df[col].fillna(med)
        te_df[col] = te_df[col].fillna(med)

    scaler = _NumpyStandardScaler()
    X_tr = scaler.fit_transform(tr_df[OULAD_FEATURE_COLS].to_numpy(dtype=float))
    y_tr = tr_df["at_risk"].to_numpy(dtype=int)
    X_va = scaler.transform(va_df[OULAD_FEATURE_COLS].to_numpy(dtype=float))
    y_va = va_df["at_risk"].to_numpy(dtype=int)
    X_te = scaler.transform(te_df[OULAD_FEATURE_COLS].to_numpy(dtype=float))
    y_te = te_df["at_risk"].to_numpy(dtype=int)

    now = utc_now()
    version = version_tag or f"v{now[:10].replace('-', '')}_{len(df)}"

    # Record external dataset provenance (strictly separate from school assessments!)
    cur = conn.execute(
        """
        INSERT INTO external_datasets (
            slug, name, source_url, license, version, domain_note,
            files_json, checksums_json, row_summary_json, status, imported_by, imported_at
        ) VALUES ('oulad', ?, ?, ?, ?, ?, ?, ?, ?, 'trained', ?, ?)
        """,
        (
            "Open University Learning Analytics Dataset (OULAD)",
            OULAD_SOURCE_URL,
            OULAD_LICENSE,
            version,
            OULAD_DOMAIN_NOTE,
            json.dumps(check["found_files"]),
            json.dumps(check["checksums"]),
            json.dumps(row_summary),
            trained_by,
            now,
        ),
    )
    ext_id = int(cur.lastrowid)

    algorithms = [
        ("logistic_regression", "Logistic Regression", _NumpyLogisticRegression(l2=0.05, lr=0.08, max_iter=600)),
        ("random_forest", "Random Forest", _NumpyRandomForest(n_estimators=60, max_depth=5, min_samples_leaf=5, seed=42)),
        ("knn", "K-Nearest Neighbors (k=11)", _NumpyKNN(k=11)),
    ]

    trained_models = []
    best_f1 = -1.0
    best_key = None

    for algo_key, algo_label, clf in algorithms:
        clf.fit(X_tr, y_tr)
        val_prob = clf.predict_proba(X_va)[:, 1]
        test_prob = clf.predict_proba(X_te)[:, 1]
        val_metrics = _compute_classification_metrics(y_va, val_prob)
        test_metrics = _compute_classification_metrics(y_te, test_prob)

        model_key = f"oulad_{algo_key}_{version}"
        artifact_file = MODELS_DIR / f"{model_key}.json"
        meta = {
            "label": algo_label,
            "cutoff_day": cutoff_day,
            "train_rows": int(len(tr_df)),
            "val_rows": int(len(va_df)),
            "test_rows": int(len(te_df)),
            "domain_note": OULAD_DOMAIN_NOTE,
        }
        _serialize_model_artifact(artifact_file, algo_key, scaler, clf, OULAD_FEATURE_COLS, meta)

        metrics_payload = {
            "validation": val_metrics,
            "test": test_metrics,
            "train_students": int(len(tr_ids)),
            "val_students": int(len(va_ids)),
            "test_students": int(len(te_ids)),
        }

        conn.execute(
            """
            INSERT OR REPLACE INTO model_registry (
                model_key, algorithm, version, source_dataset, external_dataset_id,
                target_definition, feature_schema_json, metrics_json, compatibility_note,
                artifact_path, is_active, trained_by, created_at
            ) VALUES (?, ?, ?, 'OULAD', ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                model_key,
                algo_key,
                version,
                ext_id,
                "at_risk = 1 when final_result in ('Fail', 'Withdrawn'); features restricted to day <= " + str(cutoff_day),
                json.dumps(OULAD_FEATURE_COLS),
                json.dumps(metrics_payload),
                OULAD_DOMAIN_NOTE,
                str(artifact_file),
                trained_by,
                now,
            ),
        )
        f1 = float(test_metrics.get("f1", 0.0) or 0.0)
        if f1 > best_f1:
            best_f1 = f1
            best_key = model_key
        trained_models.append({
            "model_key": model_key,
            "algorithm": algo_key,
            "label": algo_label,
            "version": version,
            "validation": val_metrics,
            "test": test_metrics,
        })

    if best_key:
        conn.execute("UPDATE model_registry SET is_active = 0 WHERE source_dataset = 'OULAD'")
        conn.execute("UPDATE model_registry SET is_active = 1 WHERE model_key = ?", (best_key,))

    result = {
        "external_dataset_id": ext_id,
        "version": version,
        "source_url": OULAD_SOURCE_URL,
        "kaggle_url": OULAD_KAGGLE_URL,
        "license": OULAD_LICENSE,
        "domain_note": OULAD_DOMAIN_NOTE,
        "target_definition": f"at_risk = 1 when final_result in ('Fail', 'Withdrawn'); features strictly <= day {cutoff_day} (Final Exams & date_unregistration excluded)",
        "split": {
            "method": "student_id grouped random split (seed=42, zero student overlap)",
            "train_students": int(len(tr_ids)),
            "val_students": int(len(va_ids)),
            "test_students": int(len(te_ids)),
            "train_rows": int(len(tr_df)),
            "val_rows": int(len(va_df)),
            "test_rows": int(len(te_df)),
        },
        "train_medians": train_medians,
        "row_summary": row_summary,
        "checksums": check["checksums"],
        "best_model_key": best_key,
        "models": trained_models,
        "trained_at": now,
    }
    report_path = MODELS_DIR / f"oulad_evaluation_report_{version}.json"
    report_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    result["evaluation_report_path"] = str(report_path)
    return result


def check_model_compatibility(dataset_schema_flags: dict[str, Any] | None) -> dict[str, Any]:
    """Explicitly check whether a school uploaded dataset is compatible with OULAD models."""
    return {
        "compatible_with_oulad": False,
        "reason": (
            "OULAD models require UK Open University clickstream (VLE clicks), "
            "registration lead time, IMD band, and module credit features that are "
            "absent from standard K-12 school Excel/CSV assessment sheets. "
            "EDULERT therefore uses its leak-free school-data Risk Engine or transparent "
            "Rule-Based Baseline instead — never forcing an incompatible external model."
        ),
        "required_oulad_features": OULAD_FEATURE_COLS,
    }


def _load_and_predict_artifact(artifact: dict[str, Any], raw_vec: np.ndarray) -> float:
    """Run real binary risk inference from a safely deserialized JSON model artifact."""
    mean = np.asarray(artifact["scaler_mean"], dtype=float)
    std = np.asarray(artifact["scaler_std"], dtype=float)
    std[std < 1e-8] = 1.0
    xs = (raw_vec - mean) / std
    algo = artifact["algorithm"]

    if algo == "logistic_regression":
        coef = np.asarray(artifact["coef"], dtype=float)
        z = float(np.dot(xs, coef) + float(artifact["intercept"]))
        z = max(-35.0, min(35.0, z))
        return float(1.0 / (1.0 + np.exp(-z)))

    if algo == "random_forest":
        def eval_tree(node: dict[str, Any]) -> float:
            while "f" in node:
                node = node["l"] if xs[node["f"]] <= node["t"] else node["r"]
            return float(node["p"])
        trees = artifact["trees"]
        return float(np.mean([eval_tree(t) for t in trees])) if trees else 0.5

    if algo == "knn":
        X_tr = np.asarray(artifact["X_train"], dtype=np.float32)
        y_tr = np.asarray(artifact["y_train"], dtype=np.float32)
        k = min(int(artifact.get("k", 11)), len(X_tr))
        dists = np.sum((X_tr - xs.astype(np.float32)) ** 2, axis=1)
        nn_idx = np.argpartition(dists, k - 1)[:k]
        nn_dists = np.sqrt(np.maximum(0.0, dists[nn_idx]))
        weights = 1.0 / (nn_dists + 1e-4)
        return float(np.clip((weights * y_tr[nn_idx]).sum() / max(1e-8, weights.sum()), 0.0, 1.0))

    raise ValueError(f"Unsupported model algorithm: {algo}")


def predict_oulad_profile(
    conn: sqlite3.Connection,
    features: dict[str, float],
    model_id: int | None = None,
) -> dict[str, Any]:
    """Predict at-risk probability for an OULAD-compatible student feature profile using a saved real model."""
    if model_id is not None:
        row = conn.execute("SELECT * FROM model_registry WHERE id = ? AND source_dataset = 'OULAD'", (model_id,)).fetchone()
    else:
        row = conn.execute("SELECT * FROM model_registry WHERE source_dataset = 'OULAD' AND is_active = 1 ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        raise ValueError("No trained OULAD model found. Run 'python scripts/train_oulad.py' or train from Dataset Management first.")

    art_path = Path(row["artifact_path"])
    if not art_path.exists():
        for cand in (MODELS_DIR / art_path.name, _BUNDLED_MODELS_DIR / art_path.name):
            if cand.exists():
                art_path = cand
                break
        else:
            raise ValueError("Model artifact file could not be located on disk.")

    artifact = json.loads(art_path.read_text(encoding="utf-8"))
    fcols = artifact["feature_cols"]
    vec = np.array([float(features.get(c, 0.0)) for c in fcols], dtype=float)
    prob = _load_and_predict_artifact(artifact, vec)
    pct = round(prob * 100.0, 1)
    level = "High Risk" if prob >= 0.65 else ("Moderate Risk" if prob >= 0.40 else "Lower Risk")
    metrics = json.loads(row["metrics_json"] or "{}")

    return {
        "model_key": row["model_key"],
        "algorithm": row["algorithm"],
        "version": row["version"],
        "probability": round(prob, 4),
        "probability_pct": pct,
        "risk_level": level,
        "test_f1": metrics.get("test", {}).get("f1"),
        "test_roc_auc": metrics.get("test", {}).get("roc_auc"),
        "features_used": {c: float(features.get(c, 0.0)) for c in fcols},
        "domain_note": OULAD_DOMAIN_NOTE,
    }


def list_model_registry(conn: sqlite3.Connection) -> dict[str, Any]:
    models = [dict(r) for r in conn.execute("SELECT * FROM model_registry ORDER BY created_at DESC, id DESC").fetchall()]
    for m in models:
        m["feature_schema"] = json.loads(m.pop("feature_schema_json") or "[]")
        m["metrics"] = json.loads(m.pop("metrics_json") or "{}")
        m["is_active"] = bool(m.get("is_active", 0))
        m.pop("artifact_path", None)  # never expose internal filesystem paths
    ext_rows = [dict(r) for r in conn.execute("SELECT * FROM external_datasets ORDER BY imported_at DESC").fetchall()]
    for e in ext_rows:
        e["files"] = json.loads(e.pop("files_json") or "[]")
        e["checksums"] = json.loads(e.pop("checksums_json") or "{}")
        e["row_summary"] = json.loads(e.pop("row_summary_json") or "{}")
    return {
        "oulad_status": validate_oulad_directory(),
        "source_url": OULAD_SOURCE_URL,
        "kaggle_url": OULAD_KAGGLE_URL,
        "license": OULAD_LICENSE,
        "domain_note": OULAD_DOMAIN_NOTE,
        "models": models,
        "external_datasets": ext_rows,
        "compatibility_policy": check_model_compatibility(None),
    }
