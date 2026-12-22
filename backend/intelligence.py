"""Phase 3: Learning Analytics, Gap Radar, Assessment Compatibility & Predictive Risk Engine.

Strict honesty principles:
- Never invents attendance, student IDs, or missing demographic data.
- Never fabricates ML accuracy or prediction probabilities.
- Uses real scikit-learn Logistic Regression / Random Forest models ONLY when sufficient
  labeled historical outcomes exist; otherwise uses a transparent rule-based baseline
  with an explicit explanation of why ML could not be trained.
- Always normalizes raw marks to percentages before comparing across mixed max_marks scales.
"""

from __future__ import annotations

import sqlite3
import time
from typing import Any

import numpy as np
import pandas as pd

from .analytics import load_filtered_df

# Lightweight in-memory TTL cache for expensive ML Predictive Risk evaluations
_RISK_CACHE: dict[tuple, tuple[float, dict[str, Any]]] = {}
_RISK_CACHE_TTL_SEC = 180.0


def clear_intelligence_cache() -> None:
    """Clear cached Predictive Risk results whenever datasets change."""
    _RISK_CACHE.clear()

# Pure NumPy ML engine (zero external C-extension DLL dependency; works reliably
# even when Windows Application Control blocks scikit-learn .pyd binaries).
SKLEARN_AVAILABLE = False
try:
    from sklearn.ensemble import RandomForestClassifier as _SkRF
    from sklearn.linear_model import LogisticRegression as _SkLR
    from sklearn.preprocessing import StandardScaler as _SkScaler
    SKLEARN_AVAILABLE = True
except Exception:
    SKLEARN_AVAILABLE = False

ML_ENGINE_AVAILABLE = True  # Pure NumPy Logistic Regression & Random Forest always available


def _sigmoid(z: np.ndarray) -> np.ndarray:
    z = np.clip(z, -35.0, 35.0)
    return 1.0 / (1.0 + np.exp(-z))


class _NumpyStandardScaler:
    def fit_transform(self, X: np.ndarray) -> np.ndarray:
        self.mean_ = np.mean(X, axis=0)
        self.std_ = np.std(X, axis=0)
        self.std_[self.std_ < 1e-8] = 1.0
        return (X - self.mean_) / self.std_

    def transform(self, X: np.ndarray) -> np.ndarray:
        return (X - self.mean_) / self.std_


class _NumpyLogisticRegression:
    """L2-regularized balanced binary Logistic Regression trained with Adam/GD."""

    def __init__(self, l2: float = 0.05, lr: float = 0.08, max_iter: int = 700):
        self.l2 = l2
        self.lr = lr
        self.max_iter = max_iter
        self.coef_: np.ndarray = np.zeros((1, 1))
        self.intercept_: float = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray) -> None:
        n, d = X.shape
        w = np.zeros(d, dtype=float)
        b = 0.0
        pos = max(1, int((y == 1).sum()))
        neg = max(1, int((y == 0).sum()))
        # Balanced class weights
        sample_w = np.where(y == 1, n / (2.0 * pos), n / (2.0 * neg))
        sw_sum = float(sample_w.sum())

        m_w = np.zeros(d, dtype=float)
        v_w = np.zeros(d, dtype=float)
        m_b, v_b = 0.0, 0.0
        b1, b2, eps = 0.9, 0.999, 1e-8

        for t in range(1, self.max_iter + 1):
            p = _sigmoid(X @ w + b)
            err = (p - y) * sample_w
            gw = (X.T @ err) / sw_sum + (self.l2 * w) / n
            gb = float(err.sum() / sw_sum)

            m_w = b1 * m_w + (1 - b1) * gw
            v_w = b2 * v_w + (1 - b2) * (gw ** 2)
            mw_hat = m_w / (1 - b1 ** t)
            vw_hat = v_w / (1 - b2 ** t)
            w -= self.lr * mw_hat / (np.sqrt(vw_hat) + eps)

            m_b = b1 * m_b + (1 - b1) * gb
            v_b = b2 * v_b + (1 - b2) * (gb ** 2)
            mb_hat = m_b / (1 - b1 ** t)
            vb_hat = v_b / (1 - b2 ** t)
            b -= self.lr * mb_hat / (np.sqrt(vb_hat) + eps)

        self.coef_ = w.reshape(1, -1)
        self.intercept_ = float(b)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        p1 = _sigmoid(X @ self.coef_[0] + self.intercept_)
        return np.column_stack([1.0 - p1, p1])


class _CARTNode:
    __slots__ = ("feature", "threshold", "left", "right", "prob")

    def __init__(self, prob: float = 0.0, feature: int = -1, threshold: float = 0.0, left=None, right=None):
        self.prob = prob
        self.feature = feature
        self.threshold = threshold
        self.left = left
        self.right = right


class _NumpyRandomForest:
    """Balanced bagged ensemble of Gini-impurity CART trees with random feature subspaces."""

    def __init__(self, n_estimators: int = 80, max_depth: int = 5, min_samples_leaf: int = 4, seed: int = 42):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.seed = seed
        self.trees: list[_CARTNode] = []
        self.feature_importances_: np.ndarray = np.zeros(1)

    @staticmethod
    def _gini(y: np.ndarray, w: np.ndarray) -> float:
        wt = w.sum()
        if wt <= 1e-12:
            return 0.0
        p1 = w[y == 1].sum() / wt
        return float(2.0 * p1 * (1.0 - p1))

    def _build(self, X: np.ndarray, y: np.ndarray, w: np.ndarray, depth: int, max_feat: int, rng: np.random.Generator, imp: np.ndarray) -> _CARTNode:
        wt = float(w.sum())
        prob = float(w[y == 1].sum() / wt) if wt > 1e-12 else 0.0
        if depth >= self.max_depth or len(y) < 2 * self.min_samples_leaf or np.all(y == y[0]):
            return _CARTNode(prob=prob)

        parent_g = self._gini(y, w)
        best_gain, best_f, best_t = 0.0, -1, 0.0
        feats = rng.choice(X.shape[1], size=min(max_feat, X.shape[1]), replace=False)

        for f in feats:
            col = X[:, f]
            uniq = np.unique(col)
            if len(uniq) < 2:
                continue
            # Evaluate up to 12 quantile candidate thresholds for speed & robustness
            if len(uniq) > 12:
                cands = np.quantile(col, np.linspace(0.1, 0.9, 12))
                cands = np.unique(cands)
            else:
                cands = (uniq[:-1] + uniq[1:]) * 0.5
            for t in cands:
                lmask = col <= t
                rmask = ~lmask
                if lmask.sum() < self.min_samples_leaf or rmask.sum() < self.min_samples_leaf:
                    continue
                wl, wr = float(w[lmask].sum()), float(w[rmask].sum())
                g_split = (wl / wt) * self._gini(y[lmask], w[lmask]) + (wr / wt) * self._gini(y[rmask], w[rmask])
                gain = (parent_g - g_split) * wt
                if gain > best_gain:
                    best_gain, best_f, best_t = gain, int(f), float(t)

        if best_f < 0:
            return _CARTNode(prob=prob)

        imp[best_f] += best_gain
        lmask = X[:, best_f] <= best_t
        left = self._build(X[lmask], y[lmask], w[lmask], depth + 1, max_feat, rng, imp)
        right = self._build(X[~lmask], y[~lmask], w[~lmask], depth + 1, max_feat, rng, imp)
        return _CARTNode(prob=prob, feature=best_f, threshold=best_t, left=left, right=right)

    def fit(self, X: np.ndarray, y: np.ndarray) -> None:
        rng = np.random.default_rng(self.seed)
        n, d = X.shape
        pos = max(1, int((y == 1).sum()))
        neg = max(1, int((y == 0).sum()))
        w_base = np.where(y == 1, n / (2.0 * pos), n / (2.0 * neg))
        max_feat = max(2, int(np.sqrt(d)))
        imp = np.zeros(d, dtype=float)
        self.trees = []
        for _ in range(self.n_estimators):
            idx = rng.integers(0, n, size=n)
            self.trees.append(self._build(X[idx], y[idx], w_base[idx], 0, max_feat, rng, imp))
        total = imp.sum()
        self.feature_importances_ = imp / total if total > 1e-12 else np.ones(d) / d

    @staticmethod
    def _pred_one(node: _CARTNode, row: np.ndarray) -> float:
        while node.feature >= 0:
            node = node.left if row[node.feature] <= node.threshold else node.right
        return node.prob

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        preds = np.zeros(len(X), dtype=float)
        for i in range(len(X)):
            row = X[i]
            preds[i] = sum(self._pred_one(t, row) for t in self.trees) / len(self.trees)
        return np.column_stack([1.0 - preds, preds])


def _stratified_entity_split(entities: list[str], labels: np.ndarray, test_size: float = 0.25, seed: int = 42) -> tuple[list[str], list[str]]:
    rng = np.random.default_rng(seed)
    pos_e = [e for e, y in zip(entities, labels) if y == 1]
    neg_e = [e for e, y in zip(entities, labels) if y == 0]
    rng.shuffle(pos_e)
    rng.shuffle(neg_e)
    np_te = max(1, int(round(len(pos_e) * test_size))) if len(pos_e) >= 2 else 0
    nn_te = max(1, int(round(len(neg_e) * test_size))) if len(neg_e) >= 2 else 0
    te = pos_e[:np_te] + neg_e[:nn_te]
    tr = pos_e[np_te:] + neg_e[nn_te:]
    return tr, te


def _roc_auc_numpy(y_true: np.ndarray, y_prob: np.ndarray) -> float | None:
    pos = y_prob[y_true == 1]
    neg = y_prob[y_true == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    # Exact Mann-Whitney U statistic AUC (handles ties via 0.5)
    diff = pos[:, None] - neg[None, :]
    auc = float((np.sum(diff > 0) + 0.5 * np.sum(diff == 0)) / (len(pos) * len(neg)))
    return round(auc, 3)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _classify_gap_severity(avg_score: float, struggling_pct: float) -> str:
    if avg_score < 42.0 or struggling_pct >= 60.0:
        return "Critical"
    if avg_score < 52.0 or struggling_pct >= 42.0:
        return "High"
    if avg_score < 64.0 or struggling_pct >= 25.0:
        return "Medium"
    return "Low"


def _compute_trend_delta(sub: pd.DataFrame, schema_flags: dict[str, Any]) -> tuple[float | None, str]:
    if not (schema_flags.get("has_date") and sub["assessment_date"].notna().any()):
        return None, "No Dates"
    tl = sub.dropna(subset=["assessment_date"]).groupby("assessment_date")["percentage"].mean().sort_index()
    if len(tl) < 2:
        return None, "Single Period"
    # Compare recent period vs earliest period
    delta = round(float(tl.iloc[-1] - tl.iloc[0]), 1)
    if delta <= -4.0:
        return delta, "Declining"
    if delta >= 4.0:
        return delta, "Improving"
    return delta, "Steady"


# ---------------------------------------------------------------------------
# 1. Data Quality & Assessment Compatibility Diagnostics
# ---------------------------------------------------------------------------

def analyze_assessment_compatibility(df: pd.DataFrame, schema_flags: dict[str, Any]) -> dict[str, Any]:
    """Detect mixed grading scales, sparse groups, missing fields & incompatible comparisons."""
    warnings: list[dict[str, str]] = []
    if df.empty:
        return {"warnings": warnings, "unique_max_marks": [], "normalized_to_pct": True, "attendance_present": False}

    # Mixed maximum marks scale detection
    unique_max = sorted({round(float(x), 1) for x in df["max_marks"].dropna().unique()})
    if len(unique_max) > 1:
        warnings.append(
            {
                "severity": "warning",
                "code": "mixed_max_marks",
                "title": "Mixed Maximum-Marks Scales Detected",
                "message": (
                    f"Filtered assessments use different maximum marks ({', '.join(str(m) for m in unique_max[:6])}). "
                    "EDULERT normalizes every score to percentage (%) so charts remain comparable — raw marks should not be compared directly."
                ),
            }
        )

    # Check differing assessment types / names across grades
    unique_assess = [str(a) for a in df["assessment_name"].dropna().unique()] if "assessment_name" in df.columns else []
    if len(unique_assess) > 1 and schema_flags.get("has_topic"):
        assess_topics = df.dropna(subset=["assessment_name", "topic"]).groupby("assessment_name")["topic"].nunique()
        if len(assess_topics) >= 2 and assess_topics.min() != assess_topics.max():
            warnings.append(
                {
                    "severity": "info",
                    "code": "uneven_topic_coverage",
                    "title": "Uneven Topic Coverage Across Assessments",
                    "message": "Different assessments cover different numbers of topics/competencies. Interpret period-over-period shifts alongside topic breakdowns rather than raw averages alone.",
                }
            )

    # Missing values check inside filtered slice
    missing_cols = []
    for col, label in [
        ("student_id", "Student ID"),
        ("grade", "Grade"),
        ("school_id", "School ID"),
        ("region", "Region / District"),
        ("subject", "Subject"),
        ("topic", "Topic / Competency"),
        ("assessment_date", "Assessment Date"),
        ("assessment_name", "Assessment Name"),
    ]:
        if col in df.columns:
            miss_n = int(df[col].isna().sum())
            if 0 < miss_n < len(df):
                missing_cols.append(f"{label} ({miss_n} missing)")
    if missing_cols:
        warnings.append(
            {
                "severity": "warning",
                "code": "partial_missing_values",
                "title": "Partial Missing Values in Active Slice",
                "message": f"Some rows are missing optional fields: {', '.join(missing_cols)}. Affected records are grouped under 'Unspecified' instead of inventing values.",
            }
        )

    # Sparse sample warnings
    if len(df) < 30:
        warnings.append(
            {
                "severity": "warning",
                "code": "small_sample_size",
                "title": "Small Sample Size",
                "message": f"Only {len(df)} assessment record(s) match the current filters. Percentages and trends may fluctuate widely.",
            }
        )

    # Missing key dimensions
    absent = []
    if not schema_flags.get("has_student_id"):
        absent.append("Student ID (individual learner counts unavailable)")
    if not schema_flags.get("has_topic"):
        absent.append("Topic/Competency (subject-level aggregation only)")
    if not schema_flags.get("has_date"):
        absent.append("Assessment Dates (trend detection disabled)")
    if not schema_flags.get("has_region"):
        absent.append("Region/District (regional heatmap unavailable)")
    if absent:
        warnings.append(
            {
                "severity": "info",
                "code": "granularity_limits",
                "title": "Dataset Granularity Notice",
                "message": f"Absent columns: {'; '.join(absent)}. Attendance data is not present and is never fabricated.",
            }
        )

    return {
        "warnings": warnings,
        "unique_max_marks": unique_max,
        "assessment_count_types": len(unique_assess),
        "normalized_to_pct": True,
        "attendance_present": False,
        "record_count": int(len(df)),
    }


# ---------------------------------------------------------------------------
# 2. Learning Gap Radar
# ---------------------------------------------------------------------------

def compute_learning_gap_radar(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    user: dict[str, Any],
    filters: dict[str, Any] | None = None,
    proficiency_threshold: float = 50.0,
) -> dict[str, Any]:
    """Identify weak subjects, topics, competencies, severity tiers & heatmaps."""
    is_admin = user.get("role") == "admin"
    schema_flags = dataset["schema_flags"]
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
            "message": "No assessment records match the selected filters.",
            "dataset": dataset,
        }

    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    unit_label = "learners" if has_student_id else "assessment records"
    compatibility = analyze_assessment_compatibility(df, schema_flags)

    # Competency / Topic-level gap analysis
    competencies: list[dict[str, Any]] = []
    for (subj, topic), sub in df.groupby(["subject_display", "topic_display"], dropna=False):
        if has_student_id:
            per_unit = sub.dropna(subset=["student_id"]).groupby("student_id")["percentage"].mean()
            unit_count = int(len(per_unit)) if len(per_unit) else int(len(sub))
            struggling_n = int((per_unit < proficiency_threshold).sum()) if len(per_unit) else int((sub["percentage"] < proficiency_threshold).sum())
        else:
            unit_count = int(len(sub))
            struggling_n = int((sub["percentage"] < proficiency_threshold).sum())

        avg_s = round(float(sub["percentage"].mean()), 1)
        med_s = round(float(sub["percentage"].median()), 1)
        std_s = round(float(sub["percentage"].std(ddof=0)), 1) if len(sub) > 1 else 0.0
        struggling_pct = round((struggling_n / unit_count) * 100.0, 1) if unit_count else 0.0
        severity = _classify_gap_severity(avg_s, struggling_pct)
        delta, trend = _compute_trend_delta(sub, schema_flags)

        competencies.append(
            {
                "subject": str(subj),
                "topic": str(topic),
                "avg_score": avg_s,
                "median_score": med_s,
                "std_dev": std_s,
                "proficiency_rate": round(100.0 - struggling_pct, 1),
                "struggling_count": struggling_n,
                "unit_count": unit_count,
                "record_count": int(len(sub)),
                "struggling_pct": struggling_pct,
                "severity": severity,
                "trend_delta": delta,
                "trend_label": trend,
            }
        )

    sev_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    competencies.sort(key=lambda c: (sev_rank[c["severity"]], c["avg_score"], -c["struggling_pct"]))

    # Subject-level summary
    subjects: list[dict[str, Any]] = []
    for subj, sub in df.groupby("subject_display", dropna=False):
        if has_student_id:
            per_unit = sub.dropna(subset=["student_id"]).groupby("student_id")["percentage"].mean()
            unit_count = int(len(per_unit)) if len(per_unit) else int(len(sub))
            struggling_n = int((per_unit < proficiency_threshold).sum()) if len(per_unit) else int((sub["percentage"] < proficiency_threshold).sum())
        else:
            unit_count = int(len(sub))
            struggling_n = int((sub["percentage"] < proficiency_threshold).sum())
        avg_s = round(float(sub["percentage"].mean()), 1)
        struggling_pct = round((struggling_n / unit_count) * 100.0, 1) if unit_count else 0.0
        delta, trend = _compute_trend_delta(sub, schema_flags)
        subjects.append(
            {
                "subject": str(subj),
                "avg_score": avg_s,
                "proficiency_rate": round(100.0 - struggling_pct, 1),
                "struggling_count": struggling_n,
                "unit_count": unit_count,
                "struggling_pct": struggling_pct,
                "severity": _classify_gap_severity(avg_s, struggling_pct),
                "trend_delta": delta,
                "trend_label": trend,
            }
        )
    subjects.sort(key=lambda s: (sev_rank[s["severity"]], s["avg_score"]))

    # Grade × Topic heatmap (top 10 weakest competencies for readability)
    weakest_topic_keys = [(c["subject"], c["topic"]) for c in competencies[:10]]
    heatmap_grades = sorted(df["grade_display"].unique().tolist())
    grade_topic_rows = []
    for g in heatmap_grades:
        vals: dict[str, float | None] = {}
        sub_g = df[df["grade_display"] == g]
        for s, t in weakest_topic_keys:
            cell_df = sub_g[(sub_g["subject_display"] == s) & (sub_g["topic_display"] == t)]
            label = f"{t}" if len({x[1] for x in weakest_topic_keys}) == len(weakest_topic_keys) else f"{s}: {t}"
            vals[label] = round(float(cell_df["percentage"].mean()), 1) if not cell_df.empty else None
        grade_topic_rows.append({"grade": g, "values": vals})
    grade_topic_cols = list(grade_topic_rows[0]["values"].keys()) if grade_topic_rows else []

    # Region × Subject heatmap (only when region exists)
    region_heatmap = None
    if schema_flags.get("has_region") and df["region"].notna().any():
        regs = sorted(df["region_display"].unique().tolist())
        subjs = sorted(df["subject_display"].unique().tolist())
        rows = []
        for r in regs:
            rv = {}
            sub_r = df[df["region_display"] == r]
            for s in subjs:
                cs = sub_r[sub_r["subject_display"] == s]
                rv[s] = round(float(cs["percentage"].mean()), 1) if not cs.empty else None
            rows.append({"region": r, "values": rv})
        region_heatmap = {"regions": regs, "subjects": subjs, "rows": rows}

    severity_counts = {
        "Critical": sum(1 for c in competencies if c["severity"] == "Critical"),
        "High": sum(1 for c in competencies if c["severity"] == "High"),
        "Medium": sum(1 for c in competencies if c["severity"] == "Medium"),
        "Low": sum(1 for c in competencies if c["severity"] == "Low"),
        "total": len(competencies),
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
        "severity_counts": severity_counts,
        "subjects": subjects,
        "competencies": competencies,
        "grade_topic_heatmap": {
            "grades": heatmap_grades,
            "topics": grade_topic_cols,
            "rows": grade_topic_rows,
        },
        "region_subject_heatmap": region_heatmap,
        "compatibility": compatibility,
    }


# ---------------------------------------------------------------------------
# 3. Performance Analytics (Comparisons & Trends)
# ---------------------------------------------------------------------------

def compute_performance_analytics(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    user: dict[str, Any],
    filters: dict[str, Any] | None = None,
    proficiency_threshold: float = 50.0,
) -> dict[str, Any]:
    """Compare grades, subjects, schools, regions, and chronological assessment trends."""
    is_admin = user.get("role") == "admin"
    schema_flags = dataset["schema_flags"]
    df = load_filtered_df(
        conn,
        dataset["id"],
        user=user,
        filters=filters,
        respect_teacher_scope=not is_admin,
    )
    if df.empty:
        return {"empty": True, "message": "No assessment records match these filters."}

    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    compatibility = analyze_assessment_compatibility(df, schema_flags)

    def summarize_dimension(col: str, out_key: str) -> list[dict[str, Any]]:
        if col not in df.columns or df[col].dropna().empty:
            return []
        res = []
        for val, sub in df.dropna(subset=[col]).groupby(col):
            avg_s = round(float(sub["percentage"].mean()), 1)
            prof_r = round(float((sub["percentage"] >= proficiency_threshold).mean() * 100.0), 1)
            delta, trend = _compute_trend_delta(sub, schema_flags)
            res.append(
                {
                    out_key: str(val),
                    "avg_score": avg_s,
                    "proficiency_rate": prof_r,
                    "struggling_pct": round(100.0 - prof_r, 1),
                    "records": int(len(sub)),
                    "learners": int(sub["student_id"].dropna().nunique()) if has_student_id else None,
                    "trend_delta": delta,
                    "trend_label": trend,
                }
            )
        res.sort(key=lambda x: -x["avg_score"])
        return res

    by_grade = summarize_dimension("grade", "grade")
    by_subject = summarize_dimension("subject", "subject")
    by_school = summarize_dimension("school_display", "school_name") if schema_flags.get("has_school_id") else []
    by_region = summarize_dimension("region", "region") if schema_flags.get("has_region") else []

    # Assessment-over-time trend
    by_assessment: list[dict[str, Any]] = []
    if schema_flags.get("has_date") and df["assessment_date"].notna().any():
        tl = (
            df.dropna(subset=["assessment_date"])
            .groupby(["assessment_date", "period_label"], dropna=False)
            .agg(
                avg_score=("percentage", "mean"),
                prof_rate=("percentage", lambda s: (s >= proficiency_threshold).mean() * 100.0),
                count=("percentage", "size"),
            )
            .reset_index()
            .sort_values("assessment_date")
        )
        by_assessment = [
            {
                "label": str(r["period_label"]),
                "date": str(r["assessment_date"]),
                "avg_score": round(float(r["avg_score"]), 1),
                "proficiency_rate": round(float(r["prof_rate"]), 1),
                "records": int(r["count"]),
            }
            for _, r in tl.iterrows()
        ]
    elif "assessment_name" in df.columns and df["assessment_name"].notna().any():
        by_assessment = [
            {
                "label": x["label"],
                "date": "",
                "avg_score": x["avg_score"],
                "proficiency_rate": x["proficiency_rate"],
                "records": x["records"],
            }
            for x in summarize_dimension("assessment_name", "label")
        ]

    # Collect improving and declining highlights across subjects, schools, grades, regions
    momentum_items: list[dict[str, Any]] = []
    for dim_label, rows, k in [
        ("Subject", by_subject, "subject"),
        ("Grade", by_grade, "grade"),
        ("School", by_school, "school_name"),
        ("Region", by_region, "region"),
    ]:
        for r in rows:
            if r["trend_delta"] is not None:
                momentum_items.append(
                    {
                        "dimension": dim_label,
                        "name": r[k],
                        "avg_score": r["avg_score"],
                        "trend_delta": r["trend_delta"],
                        "trend_label": r["trend_label"],
                    }
                )

    improving = sorted([m for m in momentum_items if m["trend_delta"] >= 2.0], key=lambda x: -x["trend_delta"])[:6]
    declining = sorted([m for m in momentum_items if m["trend_delta"] <= -2.0], key=lambda x: x["trend_delta"])[:6]

    # Regional × Subject heatmap
    region_heatmap = None
    if by_region and by_subject:
        regs = sorted(df["region"].dropna().unique().tolist())
        subjs = sorted(df["subject"].dropna().unique().tolist())
        rows = []
        for r in regs:
            vals = {}
            sr = df[df["region"] == r]
            for s in subjs:
                cs = sr[sr["subject"] == s]
                vals[str(s)] = round(float(cs["percentage"].mean()), 1) if not cs.empty else None
            rows.append({"region": str(r), "values": vals})
        region_heatmap = {"regions": [str(r) for r in regs], "subjects": [str(s) for s in subjs], "rows": rows}

    return {
        "empty": False,
        "dataset": {
            "id": dataset["id"],
            "name": dataset["name"],
            "source_type": dataset["source_type"],
        },
        "has_student_id": has_student_id,
        "overall_avg": round(float(df["percentage"].mean()), 1),
        "proficiency_rate": round(float((df["percentage"] >= proficiency_threshold).mean() * 100.0), 1),
        "by_grade": by_grade,
        "by_subject": by_subject,
        "by_school": by_school,
        "by_region": by_region,
        "by_assessment": by_assessment,
        "improving": improving,
        "declining": declining,
        "region_subject_heatmap": region_heatmap,
        "compatibility": compatibility,
    }


# ---------------------------------------------------------------------------
# 4. Predictive Risk Engine (Real ML vs Transparent Rule-Based Baseline)
# ---------------------------------------------------------------------------

FEATURE_NAMES = [
    "prior_mean",
    "recent_mean",
    "last_score",
    "trend_slope",
    "score_std",
    "below_thresh_ratio",
    "min_topic_avg",
    "last_delta",
]

FEATURE_LABELS = {
    "prior_mean": "Historical Avg Score (%)",
    "recent_mean": "Recent 2-Period Avg (%)",
    "last_score": "Latest Prior Score (%)",
    "trend_slope": "Score Trend Slope",
    "score_std": "Score Volatility (Std Dev)",
    "below_thresh_ratio": "Share Below Proficiency",
    "min_topic_avg": "Weakest Competency Avg (%)",
    "last_delta": "Latest Period Change (pts)",
}


def _extract_feature_row(
    scores_seq: list[float],
    all_prior_pcts: np.ndarray,
    topic_means: list[float],
    prof_thresh: float,
) -> dict[str, float]:
    n = len(scores_seq)
    arr = np.array(scores_seq, dtype=float)
    prior_mean = float(np.mean(all_prior_pcts)) if len(all_prior_pcts) else float(np.mean(arr))
    recent_mean = float(np.mean(arr[-min(2, n):]))
    last_score = float(arr[-1])
    slope = float(np.polyfit(np.arange(n, dtype=float), arr, 1)[0]) if n >= 2 else 0.0
    score_std = float(np.std(arr)) if n >= 2 else 0.0
    below_ratio = float((all_prior_pcts < prof_thresh).mean()) if len(all_prior_pcts) else 0.0
    min_topic = float(min(topic_means)) if topic_means else prior_mean
    last_delta = float(arr[-1] - arr[-2]) if n >= 2 else 0.0
    return {
        "prior_mean": round(prior_mean, 3),
        "recent_mean": round(recent_mean, 3),
        "last_score": round(last_score, 3),
        "trend_slope": round(slope, 3),
        "score_std": round(score_std, 3),
        "below_thresh_ratio": round(below_ratio, 3),
        "min_topic_avg": round(min_topic, 3),
        "last_delta": round(last_delta, 3),
    }


def _build_evidence_tags(
    feat: dict[str, float],
    below_count: int,
    total_count: int,
    weakest_topic: str,
    weakest_topic_subj: str,
    gap_vs_peer: float,
    peer_avg: float,
    grade: str,
    prof_thresh: float,
    at_risk_thresh: float,
) -> list[dict[str, str]]:
    """Produce structured, verifiable Why-Risk evidence items strictly from dataset facts."""
    evidence: list[dict[str, str]] = []
    below_pct = round((below_count / total_count) * 100.0, 1) if total_count else 0.0
    if feat["below_thresh_ratio"] >= 0.4 or feat["prior_mean"] < at_risk_thresh:
        evidence.append(
            {
                "type": "repeated_low",
                "label": "Repeatedly Low Scores",
                "detail": f"{below_count} of {total_count} assessments ({below_pct}%) scored below {prof_thresh:.0f}%.",
            }
        )
    if feat["trend_slope"] <= -1.2:
        evidence.append(
            {
                "type": "declining_trend",
                "label": "Declining Trajectory",
                "detail": f"Average score dropped ~{abs(feat['trend_slope']):.1f} pts per assessment period.",
            }
        )
    if feat["last_delta"] <= -8.0:
        evidence.append(
            {
                "type": "sudden_drop",
                "label": "Recent Sharp Drop",
                "detail": f"Latest period fell {abs(feat['last_delta']):.1f} pts from the previous period.",
            }
        )
    if feat["min_topic_avg"] < prof_thresh:
        evidence.append(
            {
                "type": "competency_gap",
                "label": "Competency Weakness",
                "detail": f"Consistently low in '{weakest_topic}' ({weakest_topic_subj}): {feat['min_topic_avg']:.1f}% avg.",
            }
        )
    if feat["score_std"] >= 12.0:
        evidence.append(
            {
                "type": "high_volatility",
                "label": "Volatile Performance",
                "detail": f"Wide score fluctuation across periods (std dev ±{feat['score_std']:.1f} pts).",
            }
        )
    if gap_vs_peer <= -8.0:
        evidence.append(
            {
                "type": "below_peer",
                "label": "Below Peer Benchmark",
                "detail": f"Trailing {grade} peer average ({peer_avg:.1f}%) by {abs(gap_vs_peer):.1f} pts.",
            }
        )
    if not evidence:
        evidence.append(
            {
                "type": "stable",
                "label": "Steady Performance",
                "detail": f"Consistent historical average ({feat['prior_mean']:.1f}%) above risk threshold ({at_risk_thresh:.0f}%).",
            }
        )
    return evidence


def _rule_based_probability(feat: dict[str, float], prof_thresh: float, at_risk_thresh: float) -> float:
    """Transparent interpretable baseline risk probability [0, 1] when ML is unavailable/insufficient."""
    score_pts = max(0.0, (at_risk_thresh + 18.0 - feat["recent_mean"]) * 1.35)
    trend_pts = max(0.0, -feat["trend_slope"] * 7.5)
    persist_pts = feat["below_thresh_ratio"] * 28.0
    topic_pts = max(0.0, (prof_thresh - feat["min_topic_avg"]) * 0.55)
    drop_pts = max(0.0, (-feat["last_delta"] - 6.0) * 0.8)
    raw = score_pts + trend_pts + persist_pts + topic_pts + drop_pts
    return round(float(np.clip(raw / 100.0, 0.02, 0.98)), 3)


def _evaluate_binary_model(y_true: np.ndarray, y_pred: np.ndarray, y_prob: np.ndarray) -> dict[str, Any]:
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    n = max(1, len(y_true))
    acc = (tp + tn) / n
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
    roc_auc = _roc_auc_numpy(y_true, y_prob)
    return {
        "accuracy": round(float(acc), 3),
        "precision": round(float(prec), 3),
        "recall": round(float(rec), 3),
        "f1": round(float(f1), 3),
        "roc_auc": roc_auc,
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
    }


def run_predictive_risk_engine(
    conn: sqlite3.Connection,
    dataset: dict[str, Any],
    user: dict[str, Any],
    filters: dict[str, Any] | None = None,
    proficiency_threshold: float = 50.0,
    at_risk_threshold: float = 50.0,
    model_choice: str = "auto",
) -> dict[str, Any]:
    """Run ML (Logistic Regression / Random Forest) when valid labeled history exists, else rule-based."""
    is_admin = user.get("role") == "admin"
    schema_flags = dataset["schema_flags"]
    scope_key = (
        "admin"
        if is_admin
        else (
            user.get("email", ""),
            tuple(sorted(user.get("school_ids") or [])),
            tuple(sorted(user.get("grades") or [])),
            tuple(sorted(user.get("subjects") or [])),
        )
    )
    filt_key = tuple(sorted((k, str(v)) for k, v in (filters or {}).items()))
    cache_key = (dataset["id"], scope_key, filt_key, float(proficiency_threshold), float(at_risk_threshold), str(model_choice))
    cached = _RISK_CACHE.get(cache_key)
    if cached and (time.time() - cached[0] < _RISK_CACHE_TTL_SEC):
        return cached[1]

    df = load_filtered_df(
        conn,
        dataset["id"],
        user=user,
        filters=filters,
        respect_teacher_scope=not is_admin,
    )
    if df.empty:
        return {"empty": True, "message": "No assessment records match these filters."}

    compatibility = analyze_assessment_compatibility(df, schema_flags)
    has_student_id = bool(schema_flags.get("has_student_id") and df["student_id"].notna().any())
    has_date = bool(schema_flags.get("has_date") and df["assessment_date"].notna().any())

    # Determine supported prediction granularity
    if has_student_id:
        granularity = "student"
    elif schema_flags.get("has_school_id") or schema_flags.get("has_grade"):
        granularity = "class"
    elif schema_flags.get("has_region"):
        granularity = "region"
    else:
        granularity = "dataset"

    grade_baselines = df.groupby("grade_display")["percentage"].mean().to_dict()
    subj_baselines = df.groupby(["grade_display", "subject_display"])["percentage"].mean().to_dict()
    global_mean = float(df["percentage"].mean())

    # Group entities according to available granularity
    if granularity == "student":
        grouped = list(df.dropna(subset=["student_id"]).groupby("student_id"))
    elif granularity == "class":
        grouped = list(df.groupby(["school_display", "grade_display", "subject_display"], dropna=False))
    elif granularity == "region":
        grouped = list(df.groupby("region_display", dropna=False))
    else:
        grouped = [("Active Dataset", df)]

    # Build entity current features + historical zero-leakage training examples (for ML)
    entity_rows: list[dict[str, Any]] = []
    train_X_rows: list[list[float]] = []
    train_y: list[int] = []
    train_entity_ids: list[str] = []

    for key, sub in grouped:
        if granularity == "student":
            eid = str(key)
            label = eid
            grade = str(sub["grade_display"].iloc[-1])
            school_id = str(sub["school_id"].iloc[-1]) if sub["school_id"].notna().any() else None
            school_name = str(sub["school_display"].iloc[-1])
            region = str(sub["region_display"].iloc[-1])
            peer_avg = float(grade_baselines.get(grade, global_mean))
        elif granularity == "class":
            school_name, grade, subj_k = key
            eid = f"{school_name} | {grade} | {subj_k}"
            label = f"{grade} — {subj_k} ({school_name})"
            school_id = str(sub["school_id"].iloc[-1]) if sub["school_id"].notna().any() else None
            region = str(sub["region_display"].iloc[-1])
            peer_avg = float(subj_baselines.get((grade, subj_k), global_mean))
        elif granularity == "region":
            eid = str(key)
            label = f"Region: {key}"
            grade = "All Grades"
            school_id = None
            school_name = "Multiple Schools"
            region = str(key)
            peer_avg = global_mean
        else:
            eid = "dataset"
            label = dataset["name"]
            grade = "All"
            school_id = None
            school_name = "All"
            region = "All"
            peer_avg = global_mean

        if has_date and sub["assessment_date"].notna().any():
            p_df = (
                sub.dropna(subset=["assessment_date"])
                .groupby("assessment_date")["percentage"]
                .mean()
                .sort_index()
            )
            dates = list(p_df.index)
            scores_seq = [float(v) for v in p_df.values]

            # Generate zero-leakage supervised examples across historical windows:
            # use ONLY prior periods (<= idx-1) to predict whether period idx is < at_risk_threshold
            if len(dates) >= 4:
                for idx in range(2, len(dates)):
                    cutoff_date = dates[idx - 1]
                    target_score = scores_seq[idx]
                    prior_sub = sub[sub["assessment_date"].notna() & (sub["assessment_date"] <= cutoff_date)]
                    if prior_sub.empty:
                        continue
                    prior_topics = prior_sub.groupby(["subject_display", "topic_display"])["percentage"].mean().tolist()
                    feat_hist = _extract_feature_row(
                        scores_seq[:idx],
                        prior_sub["percentage"].values.astype(float),
                        prior_topics,
                        proficiency_threshold,
                    )
                    train_X_rows.append([feat_hist[fn] for fn in FEATURE_NAMES])
                    train_y.append(1 if target_score < at_risk_threshold else 0)
                    train_entity_ids.append(eid)
        else:
            scores_seq = [float(v) for v in sub["percentage"].tolist()]

        # Current full-history features for scoring
        t_means = sub.groupby(["subject_display", "topic_display"])["percentage"].mean().sort_values()
        weakest_subj = str(t_means.index[0][0]) if len(t_means) else "General"
        weakest_topic = str(t_means.index[0][1]) if len(t_means) else "General Assessment"
        cur_feat = _extract_feature_row(
            scores_seq,
            sub["percentage"].values.astype(float),
            [float(v) for v in t_means.values],
            proficiency_threshold,
        )
        below_count = int((sub["percentage"] < proficiency_threshold).sum())
        total_count = int(len(sub))
        current_avg = round(float(sub["percentage"].mean()), 1)
        gap_vs_peer = round(current_avg - peer_avg, 1)

        evidence = _build_evidence_tags(
            cur_feat,
            below_count,
            total_count,
            weakest_topic,
            weakest_subj,
            gap_vs_peer,
            peer_avg,
            grade,
            proficiency_threshold,
            at_risk_threshold,
        )

        entity_rows.append(
            {
                "entity_id": eid,
                "label": label,
                "granularity": granularity,
                "grade": grade,
                "school_id": school_id,
                "school_name": school_name,
                "region": region,
                "current_avg": current_avg,
                "peer_avg": round(peer_avg, 1),
                "gap_vs_peer": gap_vs_peer,
                "period_count": len(scores_seq),
                "record_count": total_count,
                "weakest_subject": weakest_subj,
                "weakest_topic": weakest_topic,
                "weakest_topic_avg": round(cur_feat["min_topic_avg"], 1),
                "trend_slope": cur_feat["trend_slope"],
                "features": cur_feat,
                "evidence": evidence,
            }
        )

    # Decide whether real ML training is valid & statistically meaningful
    y_arr = np.array(train_y, dtype=int) if train_y else np.array([], dtype=int)
    pos_count = int((y_arr == 1).sum())
    neg_count = int((y_arr == 0).sum())
    unique_entities = sorted(set(train_entity_ids))

    ml_eligible = (
        ML_ENGINE_AVAILABLE
        and has_date
        and len(y_arr) >= 60
        and len(unique_entities) >= 16
        and pos_count >= 10
        and neg_count >= 10
        and model_choice != "rule_based"
    )

    fallback_reason = None
    if model_choice == "rule_based":
        fallback_reason = "Rule-based baseline manually selected for transparent comparison."
    elif not has_date:
        fallback_reason = "No assessment dates exist in the active dataset to construct zero-leakage historical training windows."
    elif len(y_arr) < 60 or len(unique_entities) < 16:
        fallback_reason = (
            f"Insufficient historical training windows ({len(y_arr)} windows across {len(unique_entities)} entities; "
            f"minimum 60 windows and 16 entities required for honest ML evaluation)."
        )
    elif pos_count < 10 or neg_count < 10:
        fallback_reason = (
            f"Class imbalance too severe for reliable ML training ({pos_count} at-risk vs {neg_count} not-at-risk labels; "
            "need at least 10 of each class)."
        )

    models_report: dict[str, Any] = {}
    selected_method = "rule_based_baseline"
    selected_label = "Rule-Based Baseline Risk Score"
    feature_importances: list[dict[str, Any]] = []
    chosen_probs: list[float] | None = None

    if ml_eligible:
        X_all = np.array(train_X_rows, dtype=float)
        ent_arr = np.array(train_entity_ids)

        # Split strictly by ENTITY so no learner/class appears in both train and holdout test
        ent_has_pos = {e: int(y_arr[ent_arr == e].max()) for e in unique_entities}
        ent_labels = np.array([ent_has_pos[e] for e in unique_entities])
        tr_ents, te_ents = _stratified_entity_split(unique_entities, ent_labels, test_size=0.25, seed=42)

        tr_mask = np.isin(ent_arr, tr_ents)
        te_mask = np.isin(ent_arr, te_ents)
        X_tr, y_tr = X_all[tr_mask], y_arr[tr_mask]
        X_te, y_te = X_all[te_mask], y_arr[te_mask]

        X_cur = np.array([[er["features"][fn] for fn in FEATURE_NAMES] for er in entity_rows], dtype=float)

        # Fit Logistic Regression (scikit-learn if allowed, else exact pure-NumPy implementation)
        scaler = _SkScaler() if SKLEARN_AVAILABLE else _NumpyStandardScaler()
        X_tr_s = scaler.fit_transform(X_tr)
        X_te_s = scaler.transform(X_te)
        X_cur_s = scaler.transform(X_cur)

        lr = _SkLR(max_iter=500, class_weight="balanced", random_state=42) if SKLEARN_AVAILABLE else _NumpyLogisticRegression(l2=0.05, lr=0.08, max_iter=700)
        lr.fit(X_tr_s, y_tr)
        lr_prob_te = lr.predict_proba(X_te_s)[:, 1]
        lr_pred_te = (lr_prob_te >= 0.5).astype(int)
        lr_metrics = _evaluate_binary_model(y_te, lr_pred_te, lr_prob_te)
        lr_raw_imp = np.abs(lr.coef_[0])
        lr_norm = lr_raw_imp / (lr_raw_imp.sum() or 1.0)
        engine_tag = "scikit-learn" if SKLEARN_AVAILABLE else "NumPy"
        models_report["logistic_regression"] = {
            "name": f"Logistic Regression ({engine_tag})",
            "type": "ml",
            "train_samples": int(len(X_tr)),
            "test_samples": int(len(X_te)),
            "train_positive_rate": round(float(y_tr.mean() * 100.0), 1),
            "test_positive_rate": round(float(y_te.mean() * 100.0), 1),
            "metrics": lr_metrics,
            "feature_importances": sorted(
                [
                    {"feature": fn, "label": FEATURE_LABELS[fn], "importance": round(float(v * 100.0), 1)}
                    for fn, v in zip(FEATURE_NAMES, lr_norm)
                ],
                key=lambda x: -x["importance"],
            ),
        }

        # Fit Random Forest (scikit-learn if allowed, else pure-NumPy CART ensemble)
        rf = (
            _SkRF(n_estimators=120, max_depth=5, min_samples_leaf=3, class_weight="balanced", random_state=42)
            if SKLEARN_AVAILABLE
            else _NumpyRandomForest(n_estimators=60, max_depth=5, min_samples_leaf=4, seed=42)
        )
        rf.fit(X_tr, y_tr)
        rf_prob_te = rf.predict_proba(X_te)[:, 1]
        rf_pred_te = (rf_prob_te >= 0.5).astype(int)
        rf_metrics = _evaluate_binary_model(y_te, rf_pred_te, rf_prob_te)
        rf_raw_imp = rf.feature_importances_
        rf_norm = rf_raw_imp / (rf_raw_imp.sum() or 1.0)
        models_report["random_forest"] = {
            "name": f"Random Forest ({engine_tag})",
            "type": "ml",
            "train_samples": int(len(X_tr)),
            "test_samples": int(len(X_te)),
            "train_positive_rate": round(float(y_tr.mean() * 100.0), 1),
            "test_positive_rate": round(float(y_te.mean() * 100.0), 1),
            "metrics": rf_metrics,
            "feature_importances": sorted(
                [
                    {"feature": fn, "label": FEATURE_LABELS[fn], "importance": round(float(v * 100.0), 1)}
                    for fn, v in zip(FEATURE_NAMES, rf_norm)
                ],
                key=lambda x: -x["importance"],
            ),
        }

        # Select model (user override or best holdout F1 -> ROC-AUC)
        if model_choice == "logistic_regression":
            pick = "logistic_regression"
        elif model_choice == "random_forest":
            pick = "random_forest"
        else:
            lr_key = (lr_metrics["f1"], lr_metrics["roc_auc"] or 0.0)
            rf_key = (rf_metrics["f1"], rf_metrics["roc_auc"] or 0.0)
            pick = "logistic_regression" if lr_key >= rf_key else "random_forest"

        selected_method = f"ml_{pick}"
        selected_label = models_report[pick]["name"]
        feature_importances = models_report[pick]["feature_importances"]
        cur_probs = lr.predict_proba(X_cur_s)[:, 1] if pick == "logistic_regression" else rf.predict_proba(X_cur)[:, 1]
        chosen_probs = [round(float(p), 3) for p in cur_probs]

    # Attach probabilities, risk bands & prediction source to every entity
    results: list[dict[str, Any]] = []
    for idx, er in enumerate(entity_rows):
        if chosen_probs is not None:
            prob = chosen_probs[idx]
            source = selected_method
        else:
            prob = _rule_based_probability(er["features"], proficiency_threshold, at_risk_threshold)
            source = "rule_based_baseline"

        risk_pct = round(prob * 100.0, 1)
        if risk_pct >= 68.0:
            risk_level = "High Risk"
        elif risk_pct >= 40.0:
            risk_level = "Watchlist"
        else:
            risk_level = "On Track"

        results.append(
            {
                **{k: v for k, v in er.items() if k != "features"},
                "risk_probability": risk_pct,
                "risk_level": risk_level,
                "prediction_source": source,
                "prediction_badge": "ML Probability" if source.startswith("ml_") else "Rule-Based Estimate",
                "primary_reason": er["evidence"][0]["detail"] if er["evidence"] else "",
            }
        )

    results.sort(key=lambda r: (-r["risk_probability"], r["current_avg"]))

    counts = {
        "high_risk": sum(1 for r in results if r["risk_level"] == "High Risk"),
        "watchlist": sum(1 for r in results if r["risk_level"] == "Watchlist"),
        "on_track": sum(1 for r in results if r["risk_level"] == "On Track"),
        "total": len(results),
    }

    # Regional risk rollup (when region exists)
    regional_risk: list[dict[str, Any]] = []
    if schema_flags.get("has_region") and granularity != "dataset":
        by_reg: dict[str, list[dict[str, Any]]] = {}
        for r in results:
            by_reg.setdefault(r["region"], []).append(r)
        for reg, items in by_reg.items():
            hr = sum(1 for i in items if i["risk_level"] == "High Risk")
            wl = sum(1 for i in items if i["risk_level"] == "Watchlist")
            regional_risk.append(
                {
                    "region": reg,
                    "total": len(items),
                    "high_risk": hr,
                    "watchlist": wl,
                    "avg_risk_prob": round(float(np.mean([i["risk_probability"] for i in items])), 1),
                    "high_risk_pct": round((hr / len(items)) * 100.0, 1) if items else 0.0,
                }
            )
        regional_risk.sort(key=lambda x: -x["high_risk_pct"])

    result = {
        "empty": False,
        "dataset": {
            "id": dataset["id"],
            "name": dataset["name"],
            "source_type": dataset["source_type"],
        },
        "granularity": granularity,
        "ml_used": bool(ml_eligible),
        "selected_method": selected_method,
        "selected_label": selected_label,
        "fallback_reason": fallback_reason,
        "at_risk_threshold": at_risk_threshold,
        "proficiency_threshold": proficiency_threshold,
        "training_summary": {
            "window_count": int(len(y_arr)),
            "entity_count": len(unique_entities),
            "positive_labels": pos_count,
            "negative_labels": neg_count,
            "target_definition": f"Next assessment period average < {at_risk_threshold:.0f}% (zero-leakage entity holdout split: 75% train / 25% test)",
            "features_used": [FEATURE_LABELS[fn] for fn in FEATURE_NAMES],
            "attendance_used": False,
        },
        "models_report": models_report,
        "feature_importances": feature_importances,
        "counts": counts,
        "regional_risk": regional_risk,
        "entities": results,
        "compatibility": compatibility,
    }
    _RISK_CACHE[cache_key] = (time.time(), result)
    return result
