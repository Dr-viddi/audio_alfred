from __future__ import annotations

import time

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

MODEL_NAMES = ["logreg", "svc", "random_forest", "gradient_boosting"]


def candidate_pipelines(random_state: int = 0) -> dict[str, Pipeline]:
    """Fresh (unfitted) Pipeline(StandardScaler -> classifier) per model name."""
    return {
        "logreg": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=2000, class_weight="balanced")),
        ]),
        # Calibrated SVC gives predict_proba without the deprecated SVC(probability=True);
        # cv=2 stays valid down to the smallest supported per-class count.
        "svc": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", CalibratedClassifierCV(
                SVC(kernel="rbf", class_weight="balanced", random_state=random_state),
                method="sigmoid", cv=2, ensemble=False)),
        ]),
        "random_forest": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", RandomForestClassifier(n_estimators=400, class_weight="balanced",
                                           random_state=random_state, n_jobs=-1)),
        ]),
        "gradient_boosting": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", GradientBoostingClassifier(random_state=random_state)),
        ]),
    }


def get_pipeline(name: str, random_state: int = 0) -> Pipeline:
    pipes = candidate_pipelines(random_state=random_state)
    if name not in pipes:
        raise KeyError(f"Unknown model '{name}'. Known: {MODEL_NAMES}")
    return pipes[name]


def _roc_auc(y_true, proba) -> float:
    return float(roc_auc_score(y_true, proba)) if len(np.unique(y_true)) > 1 else float("nan")


def cross_validate(pipe, X, y, n_splits: int = 5, random_state: int = 0) -> dict:
    """Stratified out-of-fold metrics. Folds adapt to the smallest class size."""
    smallest = int(np.bincount(y).min())
    n_splits = max(2, min(n_splits, smallest))
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    oof_proba = cross_val_predict(pipe, X, y, cv=skf, method="predict_proba")[:, 1]
    oof_pred = (oof_proba >= 0.5).astype(int)
    return {
        "cv_splits": n_splits,
        "accuracy": float(accuracy_score(y, oof_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y, oof_pred)),
        "f1": float(f1_score(y, oof_pred, zero_division=0)),
        "roc_auc": _roc_auc(y, oof_proba),
        "confusion_matrix": confusion_matrix(y, oof_pred).tolist(),
    }


def evaluate_holdout(pipe, X_train, y_train, X_test, y_test) -> dict:
    t0 = time.time()
    pipe.fit(X_train, y_train)
    fit_seconds = time.time() - t0
    proba = pipe.predict_proba(X_test)[:, 1]
    pred = (proba >= 0.5).astype(int)
    return {
        "test_accuracy": float(accuracy_score(y_test, pred)),
        "test_balanced_accuracy": float(balanced_accuracy_score(y_test, pred)),
        "test_f1": float(f1_score(y_test, pred, zero_division=0)),
        "test_roc_auc": _roc_auc(y_test, proba),
        "fit_seconds": fit_seconds,
    }
