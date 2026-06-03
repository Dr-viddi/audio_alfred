from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from .dataset import FeatureMatrix, build_feature_matrix
from .features import DEFAULT_BACKENDS, get_backend
from .model import MODEL_NAMES, cross_validate, evaluate_holdout, get_pipeline
from .persistence import ModelBundle, library_versions

LABEL_MAP = {0: "disliked", 1: "liked"}


@dataclass
class BenchmarkReport:
    table: pd.DataFrame
    best_row: dict | None
    best_bundle: ModelBundle | None
    skipped_backends: list  # list[(name, reason)]


def _align_combined(matrices: dict[str, FeatureMatrix]):
    """Concatenate features from several backends over the files they share."""
    order = list(matrices.keys())
    common = set.intersection(*(set(m.files) for m in matrices.values()))
    first = matrices[order[0]]
    ordered_files = [f for f in first.files if f in common]

    cols, names = [], []
    y_ref = None
    for name in order:
        m = matrices[name]
        idx = {f: i for i, f in enumerate(m.files)}
        rows = np.vstack([m.X[idx[f]] for f in ordered_files])
        cols.append(rows)
        names.extend(f"{name}::{fn}" for fn in m.feature_names)
        y_ref = np.array([m.y[idx[f]] for f in ordered_files], dtype=int)

    X = np.hstack(cols).astype(np.float32)
    fm = FeatureMatrix(X=X, y=y_ref, files=ordered_files, feature_names=names, skipped=[])
    return fm, order


def _evaluate_feature_set(fm: FeatureMatrix, models, cv_splits, test_size, random_state, min_per_class, log):
    counts = np.bincount(fm.y, minlength=2)
    if counts.min() < min_per_class:
        log(f"    ! skip: a class has {counts.min()} < {min_per_class} usable tracks")
        return []

    do_holdout = counts.min() >= 5 and 0.0 < test_size < 0.9
    if do_holdout:
        X_tr, X_te, y_tr, y_te = train_test_split(
            fm.X, fm.y, test_size=test_size, stratify=fm.y, random_state=random_state
        )
    else:
        X_tr, y_tr, X_te, y_te = fm.X, fm.y, None, None

    rows = []
    for mname in models:
        try:
            cv = cross_validate(get_pipeline(mname, random_state), X_tr, y_tr, cv_splits, random_state)
        except KeyError as exc:
            log(f"    ! {exc}")
            continue
        row = {
            "n_train": int(len(y_tr)),
            "cv_roc_auc": cv["roc_auc"],
            "cv_accuracy": cv["accuracy"],
            "cv_balanced_accuracy": cv["balanced_accuracy"],
            "cv_f1": cv["f1"],
            "model": mname,
        }
        if do_holdout:
            ev = evaluate_holdout(get_pipeline(mname, random_state), X_tr, y_tr, X_te, y_te)
            row.update({
                "n_test": int(len(y_te)),
                "test_roc_auc": ev["test_roc_auc"],
                "test_accuracy": ev["test_accuracy"],
                "test_balanced_accuracy": ev["test_balanced_accuracy"],
                "test_f1": ev["test_f1"],
            })
        rows.append(row)
    return rows


def run_benchmark(
    liked_dir,
    disliked_dir,
    cfg,
    backends=None,
    models=None,
    cv_splits: int = 5,
    test_size: float = 0.2,
    random_state: int = 0,
    use_cache: bool = True,
    log=print,
) -> BenchmarkReport:
    requested = list(backends) if backends else (DEFAULT_BACKENDS + ["combined"])
    if "auto" in requested:
        requested = DEFAULT_BACKENDS + ["combined"]
    models = list(models) if models else list(MODEL_NAMES)

    want_combined = "combined" in requested
    real_names = [b for b in requested if b != "combined"]

    # 1. Extract features per available real backend.
    matrices: dict[str, FeatureMatrix] = {}
    skipped_backends: list = []
    for name in real_names:
        try:
            backend = get_backend(name)
        except KeyError as exc:
            log(f"  ! skip '{name}': {exc}")
            skipped_backends.append((name, str(exc)))
            continue
        ok, reason = backend.available()
        if not ok:
            log(f"  ! skip backend '{name}': {reason}")
            skipped_backends.append((name, reason))
            continue
        log(f"  -> extracting features with '{name}' ...")
        m = build_feature_matrix(liked_dir, disliked_dir, backend, cfg, use_cache=use_cache)
        note = f", {len(m.skipped)} skipped" if m.skipped else ""
        log(f"     {m.X.shape[0]} tracks x {m.X.shape[1]} features{note}")
        matrices[name] = m

    if not matrices:
        raise RuntimeError(
            "No usable feature backends. The 'handcrafted' backend needs only core deps; "
            "install embedding backends with `pip install -e \".[all]\"`."
        )

    # 2. Assemble the feature sets to score (each real backend + optional combined).
    feature_sets: dict[str, FeatureMatrix] = dict(matrices)
    combined_order = None
    if want_combined:
        if len(matrices) >= 2:
            fm_c, combined_order = _align_combined(matrices)
            feature_sets["combined"] = fm_c
            log(f"  -> combined: {fm_c.X.shape[0]} shared tracks x {fm_c.X.shape[1]} features "
                f"({' + '.join(combined_order)})")
        else:
            log("  ! skip 'combined': needs >= 2 available backends")

    # 3. Score every (feature set x model).
    all_rows = []
    for fname, fm in feature_sets.items():
        log(f"  -> scoring '{fname}' across {len(models)} models ...")
        for row in _evaluate_feature_set(fm, models, cv_splits, test_size, random_state,
                                         cfg.min_per_class, log):
            row["backend"] = fname
            all_rows.append(row)

    if not all_rows:
        raise RuntimeError("Nothing could be scored (check class sizes / data).")

    table = pd.DataFrame(all_rows)
    sort_key = "test_roc_auc" if "test_roc_auc" in table.columns else "cv_roc_auc"
    front = ["backend", "model", sort_key]
    table = table[front + [c for c in table.columns if c not in front]]
    table = table.sort_values(sort_key, ascending=False, na_position="last").reset_index(drop=True)

    # 4. Refit the winner on ALL of its feature set and build a deployable bundle.
    best_row = table.iloc[0].to_dict()
    best_backend, best_model = best_row["backend"], best_row["model"]
    fm_best = feature_sets[best_backend]
    pipeline = get_pipeline(best_model, random_state).fit(fm_best.X, fm_best.y)
    bundle = ModelBundle(
        pipeline=pipeline,
        backend=best_backend,
        component_backends=(combined_order if best_backend == "combined" else None),
        feature_names=fm_best.feature_names,
        load_params=cfg.load_params(),
        label_map=LABEL_MAP,
        metrics=best_row,
        versions=library_versions(),
    )
    return BenchmarkReport(table=table, best_row=best_row, best_bundle=bundle,
                           skipped_backends=skipped_backends)


def train_one(
    liked_dir,
    disliked_dir,
    cfg,
    backend_name: str,
    model_name: str,
    cv_splits: int = 5,
    use_cache: bool = True,
    random_state: int = 0,
    log=print,
):
    """Train a single (backend, model) and return (ModelBundle, cv_metrics)."""
    if backend_name == "combined":
        matrices: dict[str, FeatureMatrix] = {}
        for name in DEFAULT_BACKENDS:
            backend = get_backend(name)
            ok, reason = backend.available()
            if not ok:
                log(f"  ! skip '{name}': {reason}")
                continue
            matrices[name] = build_feature_matrix(liked_dir, disliked_dir, backend, cfg, use_cache=use_cache)
        if len(matrices) < 2:
            raise RuntimeError("'combined' needs >= 2 available backends.")
        fm, component = _align_combined(matrices)
    else:
        backend = get_backend(backend_name)
        ok, reason = backend.available()
        if not ok:
            raise RuntimeError(f"backend '{backend_name}' unavailable: {reason}")
        fm = build_feature_matrix(liked_dir, disliked_dir, backend, cfg, use_cache=use_cache)
        component = None

    counts = np.bincount(fm.y, minlength=2)
    if counts.min() < cfg.min_per_class:
        raise RuntimeError(f"a class has {int(counts.min())} < {cfg.min_per_class} usable tracks.")

    cv = cross_validate(get_pipeline(model_name, random_state), fm.X, fm.y, cv_splits, random_state)
    pipeline = get_pipeline(model_name, random_state).fit(fm.X, fm.y)
    metrics = {
        "backend": backend_name, "model": model_name, "n_train": int(len(fm.y)),
        "cv_roc_auc": cv["roc_auc"], "cv_accuracy": cv["accuracy"],
        "cv_balanced_accuracy": cv["balanced_accuracy"], "cv_f1": cv["f1"],
    }
    bundle = ModelBundle(
        pipeline=pipeline, backend=backend_name, component_backends=component,
        feature_names=fm.feature_names, load_params=cfg.load_params(),
        label_map=LABEL_MAP, metrics=metrics, versions=library_versions(),
    )
    return bundle, cv


def format_leaderboard(table: pd.DataFrame, max_rows: int = 30) -> str:
    show = table.head(max_rows).copy()
    for col in show.columns:
        if show[col].dtype.kind == "f":
            show[col] = show[col].map(lambda v: "" if pd.isna(v) else f"{v:.3f}")
    return show.to_string(index=False)
