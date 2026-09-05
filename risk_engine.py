"""Combine ML fraud probability with explainable rule-based risk signals."""

from __future__ import annotations

from typing import Any

from models import RiskFactor, RiskResult, recommended_action_for, risk_level_from_score


AMOUNT_ANOMALY_RATIO = 2.5
AMOUNT_ANOMALY_ABS = 8000
VELOCITY_THRESHOLD = 5
NEW_ACCOUNT_DAYS = 14
NEW_ACCOUNT_HIGH_AMOUNT = 800
FAILED_THRESHOLD = 3

# Point contributions (rules + ML must land demo IDs in distinct bands)
W_ML = 30.0
W_AMOUNT = 10.0
W_VELOCITY = 10.0
W_NEW_DEVICE = 6.0
W_NEW_IP = 6.0
W_GEO = 10.0
W_FAILED = 10.0
W_NEW_ACCOUNT_HIGH = 12.0
W_CHARGEBACK = 8.0
CHARGEBACK_CAP = 20.0


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def detect_amount_anomaly(tx: dict[str, Any]) -> RiskFactor | None:
    amount = _as_float(tx.get("amount"))
    avg = _as_float(tx.get("average_customer_amount"), 1.0) or 1.0
    ratio = amount / avg
    if amount >= AMOUNT_ANOMALY_ABS or ratio >= AMOUNT_ANOMALY_RATIO:
        reason = (
            f"Amount {amount:.2f} is {ratio:.1f}x the customer's average ({avg:.2f})"
            if ratio >= AMOUNT_ANOMALY_RATIO
            else f"Amount {amount:.2f} exceeds the high-value threshold of {AMOUNT_ANOMALY_ABS:.0f}"
        )
        return RiskFactor("amount_anomaly", reason, W_AMOUNT)
    return None


def detect_high_velocity(tx: dict[str, Any]) -> RiskFactor | None:
    velocity = _as_int(tx.get("transactions_last_1_hour"))
    if velocity >= VELOCITY_THRESHOLD:
        return RiskFactor(
            "high_transaction_velocity",
            f"{velocity} transactions in the last hour (threshold {VELOCITY_THRESHOLD})",
            W_VELOCITY,
        )
    return None


def detect_new_device(tx: dict[str, Any]) -> RiskFactor | None:
    if _as_int(tx.get("is_new_device")):
        return RiskFactor("new_device", "Payment originated from a device not seen on this customer before", W_NEW_DEVICE)
    return None


def detect_new_ip(tx: dict[str, Any]) -> RiskFactor | None:
    if _as_int(tx.get("is_new_ip")):
        return RiskFactor("new_ip", f"New IP address observed: {tx.get('ip_address', 'unknown')}", W_NEW_IP)
    return None


def detect_geo_mismatch(tx: dict[str, Any]) -> RiskFactor | None:
    country = str(tx.get("country") or "")
    billing = str(tx.get("billing_country") or "")
    if country and billing and country != billing:
        return RiskFactor(
            "geographic_mismatch",
            f"Transaction country {country} does not match billing country {billing}",
            W_GEO,
        )
    return None


def detect_failed_transactions(tx: dict[str, Any]) -> RiskFactor | None:
    failed = _as_int(tx.get("failed_transactions"))
    if failed >= FAILED_THRESHOLD:
        contribution = min(W_FAILED, failed * 2.5)
        return RiskFactor(
            "failed_transactions",
            f"{failed} previous failed payments on this customer",
            contribution,
        )
    return None


def detect_new_account_high_amount(tx: dict[str, Any]) -> RiskFactor | None:
    age = _as_int(tx.get("account_age_days"))
    amount = _as_float(tx.get("amount"))
    if age < NEW_ACCOUNT_DAYS and amount >= NEW_ACCOUNT_HIGH_AMOUNT:
        return RiskFactor(
            "new_account_high_amount",
            f"Account is only {age} days old and amount {amount:.2f} is high for a new account",
            W_NEW_ACCOUNT_HIGH,
        )
    return None


def detect_previous_chargebacks(tx: dict[str, Any]) -> RiskFactor | None:
    cbs = _as_int(tx.get("previous_chargebacks"))
    if cbs >= 1:
        contribution = min(CHARGEBACK_CAP, cbs * W_CHARGEBACK)
        return RiskFactor(
            "previous_chargebacks",
            f"Customer has {cbs} previous chargeback(s)",
            contribution,
        )
    return None


RULE_DETECTORS = [
    detect_amount_anomaly,
    detect_high_velocity,
    detect_new_device,
    detect_new_ip,
    detect_geo_mismatch,
    detect_failed_transactions,
    detect_new_account_high_amount,
    detect_previous_chargebacks,
]


def collect_risk_factors(tx: dict[str, Any]) -> list[RiskFactor]:
    factors: list[RiskFactor] = []
    for detector in RULE_DETECTORS:
        hit = detector(tx)
        if hit is not None:
            factors.append(hit)
    return factors


def assess_transaction(tx: dict[str, Any], fraud_probability: float) -> RiskResult:
    """Blend ML probability (0-1) with rule contributions into a 0-100 score."""
    fraud_probability = float(max(0.0, min(1.0, fraud_probability)))
    factors = collect_risk_factors(tx)
    ml_points = fraud_probability * W_ML
    if ml_points >= 8:
        factors.insert(
            0,
            RiskFactor(
                "ml_fraud_probability",
                f"Model estimated fraud probability of {fraud_probability:.1%}",
                ml_points,
            ),
        )
    rule_points = sum(f.contribution for f in factors if f.name != "ml_fraud_probability")
    score = min(100.0, ml_points + rule_points)
    level = risk_level_from_score(score)
    action, reason = recommended_action_for(score, factors)
    return RiskResult(
        risk_score=round(score, 2),
        risk_level=level,
        fraud_probability=fraud_probability,
        risk_factors=factors,
        recommended_action=action,
        action_reason=reason,
    )
