"""Train Logistic Regression and Random Forest; persist the better model and real metrics."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline

from fraud_detector import feature_matrix
from generate_data import generate_transactions
from models import DATA_PATH, METRICS_PATH, MODEL_DIR, MODEL_PATH


def _metrics(y_true, y_pred, y_proba) -> dict[str, float]:
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, y_proba)),
    }


def load_dataset() -> pd.DataFrame:
    if DATA_PATH.exists():
        return pd.read_csv(DATA_PATH)
    df = generate_transactions()
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(DATA_PATH, index=False)
    return df


def train() -> dict:
    df = load_dataset()
    # Keep labeled synthetic rows for supervised training; demo IDs stay in the CSV
    # but can dominate evaluation if left in. Train/test on non-demo rows only.
    train_df = df[~df["transaction_id"].astype(str).str.startswith("DEMO_")].copy()
    X = feature_matrix(train_df)
    y = train_df["is_fraud"].astype(int)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    lr = Pipeline(
        [
            ("scaler", StandardScaler()),
            (
                "clf",
                LogisticRegression(max_iter=2000, class_weight="balanced", random_state=42),
            ),
        ]
    )
    rf = RandomForestClassifier(
        n_estimators=160,
        max_depth=12,
        min_samples_leaf=4,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )

    lr.fit(X_train, y_train)
    rf.fit(X_train, y_train)

    lr_proba = lr.predict_proba(X_test)[:, 1]
    rf_proba = rf.predict_proba(X_test)[:, 1]
    lr_pred = (lr_proba >= 0.5).astype(int)
    rf_pred = (rf_proba >= 0.5).astype(int)

    results = {
        "logistic_regression": _metrics(y_test, lr_pred, lr_proba),
        "random_forest": _metrics(y_test, rf_pred, rf_proba),
        "n_rows": int(len(train_df)),
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "fraud_rate": float(y.mean()),
        "test_size": 0.25,
        "threshold": 0.5,
    }

    # Select by F1 then ROC-AUC so a high-recall/low-precision model is not preferred blindly
    lr_score = (results["logistic_regression"]["f1"], results["logistic_regression"]["roc_auc"])
    rf_score = (results["random_forest"]["f1"], results["random_forest"]["roc_auc"])
    if rf_score >= lr_score:
        selected_name = "random_forest"
        selected_model = rf
        selected_metrics = results["random_forest"]
    else:
        selected_name = "logistic_regression"
        selected_model = lr
        selected_metrics = results["logistic_regression"]

    results["selected_model"] = selected_name
    results["selected_metrics"] = selected_metrics

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model": selected_model,
        "model_name": selected_name,
        "metrics": selected_metrics,
        "all_metrics": results,
        "feature_columns": list(X.columns),
    }
    joblib.dump(bundle, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
    print(f"Saved {selected_name} to {MODEL_PATH}")
    return results


if __name__ == "__main__":
    train()
