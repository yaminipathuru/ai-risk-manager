"""Shared constants, feature schema, and small data helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
MODEL_DIR = ROOT / "model"
DATA_PATH = DATA_DIR / "transactions.csv"
MODEL_PATH = MODEL_DIR / "fraud_model.pkl"
METRICS_PATH = MODEL_DIR / "metrics.json"
DB_PATH = ROOT / "merchant_risk.db"

FEATURE_COLUMNS = [
    "amount",
    "account_age_days",
    "previous_transactions",
    "failed_transactions",
    "previous_chargebacks",
    "average_customer_amount",
    "transactions_last_1_hour",
    "is_new_device",
    "is_new_ip",
    "geo_mismatch",
    "amount_ratio",
    "pm_card",
    "pm_upi",
    "pm_netbanking",
    "pm_wallet",
    "pm_emi",
]

PAYMENT_METHODS = ["card", "upi", "netbanking", "wallet", "emi"]

RISK_LEVELS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")

DEMO_IDS = ("DEMO_LOW", "DEMO_MEDIUM", "DEMO_HIGH", "DEMO_CRITICAL")


@dataclass
class RiskFactor:
    name: str
    reason: str
    contribution: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "reason": self.reason,
            "contribution": round(float(self.contribution), 2),
        }


@dataclass
class RiskResult:
    risk_score: float
    risk_level: str
    fraud_probability: float
    risk_factors: list[RiskFactor] = field(default_factory=list)
    recommended_action: str = ""
    action_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "risk_score": round(float(self.risk_score), 2),
            "risk_level": self.risk_level,
            "fraud_probability": round(float(self.fraud_probability), 4),
            "risk_factors": [f.to_dict() for f in self.risk_factors],
            "recommended_action": self.recommended_action,
            "action_reason": self.action_reason,
        }


def risk_level_from_score(score: float) -> str:
    if score < 30:
        return "LOW"
    if score < 60:
        return "MEDIUM"
    if score < 80:
        return "HIGH"
    return "CRITICAL"


def recommended_action_for(score: float, risk_factors: list[RiskFactor] | None = None) -> tuple[str, str]:
    """Map risk score to an operational action and a short explanation."""
    level = risk_level_from_score(score)
    names = {f.name for f in (risk_factors or [])}
    if level == "LOW":
        return (
            "ALLOW",
            "Risk is low. No material fraud signals were found, so the transaction can be processed normally.",
        )
    if level == "MEDIUM":
        return (
            "ALLOW_WITH_MONITORING",
            "Some risk signals are present but not severe. Allow the payment and continue monitoring the merchant/customer.",
        )
    if level == "HIGH":
        return (
            "STEP_UP_AUTHENTICATION",
            "Multiple elevated risk signals were detected. Require additional authentication before completing the payment.",
        )
    chargebacks = "previous_chargebacks" in names
    extreme = score >= 90 or chargebacks
    if extreme:
        return (
            "DECLINE",
            "Score is in the critical band with severe fraud indicators (for example chargebacks or stacked high-risk rules). Decline to protect the merchant.",
        )
    return (
        "HOLD_FOR_REVIEW",
        "Score is critical. Place the transaction on hold so an analyst can review the evidence before a final decision.",
    )
