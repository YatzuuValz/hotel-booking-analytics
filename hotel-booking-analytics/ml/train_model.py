"""Train the cancellation model and save it to the storage bucket models/.

Run with:  python -m ml.train_model   (skips if a model exists; FORCE_RETRAIN=1 to retrain)

Only outcomes that were already known at prediction time are used ("as-of" training):
* pool       = historical bookings whose stay ended before the replay cut-off, so their
               final status (cancelled / checked out / no-show) was known by then.
               Selection is by departure date, which does not depend on the label.
* train      = oldest 80% of the pool (by booking_date), keeping only stays that ended
               before the first validation booking was made
* validation = newest 20% of the pool -> pick the model, check risk thresholds
* test       = the replay part (exactly the bookings the stream will send)

Logistic Regression (baseline) and Random Forest are compared on validation ROC-AUC.
The winner is refit on the whole as-of training pool and saved as one scikit-learn Pipeline.
"""
import io
import time
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (confusion_matrix, f1_score, precision_score, recall_score,
                             roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from common import config, storage
from ml.features import CATEGORICAL, FEATURES, LEAKAGE_COLUMNS, NUMERIC, feature_frame, risk_level

RANDOM_STATE = 42


def log(msg: str) -> None:
    print(f"[train] {msg}", flush=True)


def make_pipeline(kind: str) -> Pipeline:
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=30), CATEGORICAL),
        ("num", StandardScaler(), NUMERIC),
    ])
    if kind == "logistic_regression":
        model = LogisticRegression(max_iter=3000, C=1.0)
    else:
        model = RandomForestClassifier(
            n_estimators=200, max_depth=20, min_samples_leaf=3,
            n_jobs=2, random_state=RANDOM_STATE,  # 2 cores keeps memory use low on laptops
        )
    return Pipeline([("preprocess", pre), ("model", model)])


def precision_at_k(y_true: np.ndarray, scores: np.ndarray, fraction: float = 0.10) -> float:
    """Of the top 10% riskiest bookings, how many really cancelled."""
    k = max(1, int(len(scores) * fraction))
    top = np.argsort(-scores)[:k]
    return float(np.mean(y_true[top]))


def evaluate(y_true, scores, threshold: float | None = None) -> dict:
    threshold = config.DECISION_THRESHOLD if threshold is None else threshold
    y_true = np.asarray(y_true).astype(int)
    pred = (scores >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    return {
        "rows": int(len(y_true)),
        "cancel_rate": round(float(y_true.mean()), 4),
        "threshold": threshold,
        "precision": round(float(precision_score(y_true, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, scores)), 4) if len(set(y_true)) > 1 else None,
        "precision_at_10pct": round(precision_at_k(y_true, scores), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def band_table(y_true, scores, medium: float, high: float) -> list[dict]:
    """How many bookings fall in each risk level, and how many of them really cancelled."""
    y_true = np.asarray(y_true).astype(int)
    levels = np.array([risk_level(s, medium, high) for s in scores])
    rows = []
    for level in ("Rendah", "Sedang", "Tinggi"):
        mask = levels == level
        rows.append({
            "risk_level": level,
            "bookings": int(mask.sum()),
            "share": round(float(mask.mean()), 4),
            "actual_cancel_rate": round(float(y_true[mask].mean()), 4) if mask.any() else None,
        })
    return rows


def feature_importance(pipe: Pipeline) -> list[dict]:
    names = pipe.named_steps["preprocess"].get_feature_names_out()
    model = pipe.named_steps["model"]
    if hasattr(model, "feature_importances_"):
        values = model.feature_importances_
    else:
        values = np.abs(model.coef_[0])
    totals = {f: 0.0 for f in FEATURES}
    for name, value in zip(names, values):
        block, column = name.split("__", 1)
        if block == "num":
            totals[column] += float(value)
            continue
        # one-hot column "country_PRT" -> original feature "country" (longest match first)
        for feature in sorted(CATEGORICAL, key=len, reverse=True):
            if column == feature or column.startswith(feature + "_"):
                totals[feature] += float(value)
                break
    total = sum(totals.values()) or 1.0
    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    return [{"feature": f, "importance": round(v / total, 4)} for f, v in ranked]


def main() -> None:
    started = time.time()
    s3 = storage.s3_client()
    storage.wait_for_s3(s3)
    retrain = config.FORCE_RELOAD or config.FORCE_RETRAIN
    if storage.exists(s3, config.BUCKET_MODELS, config.MODEL_META_KEY) and not retrain:
        log("Model sudah ada di storage, training dilewati (set FORCE_RETRAIN=1 untuk melatih ulang)")
        return

    historical = storage.get_parquet(s3, config.BUCKET_CLEAN, config.HISTORICAL_KEY)
    replay = storage.get_parquet(s3, config.BUCKET_CLEAN, config.REPLAY_KEY)
    cutoff = replay["booking_date"].min()

    # As-of training: only stays that ended before the cut-off, so every label was known by then.
    departure = historical["arrival_date"] + pd.to_timedelta(historical["total_nights"], unit="D")
    pool = historical[departure < cutoff].sort_values(["booking_date", "booking_id"]).reset_index(drop=True)
    pool_departure = pool["arrival_date"] + pd.to_timedelta(pool["total_nights"], unit="D")

    cut = int(len(pool) * 0.8)
    valid_start = pool.loc[cut, "booking_date"]
    train = pool.iloc[:cut][pool_departure.iloc[:cut] < valid_start]
    valid = pool.iloc[cut:]
    X_train, y_train = feature_frame(train), train["is_canceled"].astype(int).to_numpy()
    X_valid, y_valid = feature_frame(valid), valid["is_canceled"].astype(int).to_numpy()
    log(f"Cut-off {cutoff.date()}: pool {len(pool)} dari {len(historical)} historis, "
        f"train {len(train)}, validasi {len(valid)} (mulai {valid_start.date()}), test (replay) {len(replay)}")

    candidates = {}
    for kind in ("logistic_regression", "random_forest"):
        t = time.time()
        pipe = make_pipeline(kind).fit(X_train, y_train)
        scores = pipe.predict_proba(X_valid)[:, 1]
        candidates[kind] = {"pipe": pipe, "scores": scores, "metrics": evaluate(y_valid, scores)}
        log(f"{kind}: ROC-AUC validasi {candidates[kind]['metrics']['roc_auc']} ({time.time() - t:.0f} dtk)")

    best = max(candidates, key=lambda k: candidates[k]["metrics"]["roc_auc"] or 0)
    log(f"Model terpilih: {best}")

    medium, high = config.RISK_MEDIUM, config.RISK_HIGH
    bands_valid = band_table(y_valid, candidates[best]["scores"], medium, high)

    final = make_pipeline(best).fit(feature_frame(pool), pool["is_canceled"].astype(int))
    test_scores = final.predict_proba(feature_frame(replay))[:, 1]
    y_test = replay["is_canceled"].astype(int).to_numpy()

    version = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    metadata = {
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "model_type": best,
        "features": FEATURES,
        "excluded_for_leakage": LEAKAGE_COLUMNS,
        "training_rule": "as-of: hanya booking yang menginapnya selesai sebelum cut-off",
        "cutoff_booking_date": str(cutoff.date()),
        "validation_start_booking_date": str(valid_start.date()),
        "thresholds": {"medium": medium, "high": high},
        "rows": {"train": len(train), "validation": len(valid), "training_pool": len(pool),
                 "historical_total": len(historical), "test_replay": len(replay)},
        "validation": {k: v["metrics"] for k, v in candidates.items()},
        "risk_bands_validation": bands_valid,
        "test_replay": evaluate(y_test, test_scores),
        "risk_bands_test_replay": band_table(y_test, test_scores, medium, high),
        "feature_importance": feature_importance(final),
    }

    buf = io.BytesIO()
    joblib.dump(final, buf, compress=3)
    # Model first, metadata last: the consumer reloads when the metadata version changes,
    # so by then the new model file is already in place.
    storage.put_bytes(s3, config.BUCKET_MODELS, config.MODEL_KEY, buf.getvalue())
    storage.put_json(s3, config.BUCKET_MODELS, config.MODEL_META_KEY, metadata)
    t = metadata["test_replay"]
    log(f"Test replay: ROC-AUC {t['roc_auc']}, precision {t['precision']}, recall {t['recall']}, "
        f"precision@10% {t['precision_at_10pct']}")
    log(f"Model {version} disimpan ke {config.BUCKET_MODELS}/{config.MODEL_KEY} "
        f"({len(buf.getvalue()) / 1e6:.1f} MB, {time.time() - started:.0f} dtk)")


if __name__ == "__main__":
    main()
