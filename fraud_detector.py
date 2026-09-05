"""Feature engineering, model loading, and fraud probability prediction."""

from __future__ import annotations

from typing import Any

import joblib
import numpy as np
import pandas as pd

from models import FEATURE_COLUMNS, MODEL_PATH, PAYMENT_METHODS


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["geo_mismatch"] = (out["country"].astype(str) != out["billing_country"].astype(str)).astype(int)
    avg = out["average_customer_amount"].replace(0, np.nan)
    out["amount_ratio"] = (out["amount"] / avg).fillna(1.0).clip(0, 50)
    pm = out["payment_method"].astype(str).str.lower()
    for method in PAYMENT_METHODS:
        out[f"pm_{method}"] = (pm == method).astype(int)
    for col in FEATURE_COLUMNS:
        if col not in out.columns:
            out[col] = 0
    return out


def feature_matrix(df: pd.DataFrame) -> pd.DataFrame:
    feats = engineer_features(df)
    return feats[FEATURE_COLUMNS].astype(float)


def load_bundle() -> dict[str, Any]:
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Model not found at {MODEL_PATH}. Run `python train_model.py` first."
        )
    return joblib.load(MODEL_PATH)


def predict_fraud_probability(transaction: dict[str, Any], bundle: dict[str, Any] | None = None) -> float:
    bundle = bundle or load_bundle()
    model = bundle["model"]
    row = pd.DataFrame([transaction])
    X = feature_matrix(row)
    proba = model.predict_proba(X)[0]
    # class 1 = fraud
    classes = list(model.classes_)
    fraud_index = classes.index(1) if 1 in classes else 1
    return float(proba[fraud_index])


def predict_label(transaction: dict[str, Any], bundle: dict[str, Any] | None = None, threshold: float = 0.5) -> int:
    return int(predict_fraud_probability(transaction, bundle) >= threshold)
