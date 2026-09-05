from models import recommended_action_for, risk_level_from_score
from risk_engine import (
    assess_transaction,
    collect_risk_factors,
    detect_amount_anomaly,
    detect_failed_transactions,
    detect_geo_mismatch,
    detect_high_velocity,
    detect_new_account_high_amount,
    detect_new_device,
    detect_new_ip,
    detect_previous_chargebacks,
)
from generate_data import demo_rows


def test_risk_level_bands():
    assert risk_level_from_score(0) == "LOW"
    assert risk_level_from_score(29) == "LOW"
    assert risk_level_from_score(30) == "MEDIUM"
    assert risk_level_from_score(59) == "MEDIUM"
    assert risk_level_from_score(60) == "HIGH"
    assert risk_level_from_score(79) == "HIGH"
    assert risk_level_from_score(80) == "CRITICAL"
    assert risk_level_from_score(100) == "CRITICAL"


def test_recommended_actions():
    assert recommended_action_for(10)[0] == "ALLOW"
    assert recommended_action_for(45)[0] == "ALLOW_WITH_MONITORING"
    assert recommended_action_for(70)[0] == "STEP_UP_AUTHENTICATION"
    action, reason = recommended_action_for(85)
    assert action in {"HOLD_FOR_REVIEW", "DECLINE"}
    assert reason


def test_amount_anomaly_rule():
    hit = detect_amount_anomaly({"amount": 5000, "average_customer_amount": 100})
    assert hit is not None
    assert hit.contribution > 0
    miss = detect_amount_anomaly({"amount": 100, "average_customer_amount": 100})
    assert miss is None


def test_velocity_and_device_ip_geo():
    assert detect_high_velocity({"transactions_last_1_hour": 7}) is not None
    assert detect_high_velocity({"transactions_last_1_hour": 1}) is None
    assert detect_new_device({"is_new_device": 1}) is not None
    assert detect_new_ip({"is_new_ip": 1, "ip_address": "1.1.1.1"}) is not None
    assert detect_geo_mismatch({"country": "US", "billing_country": "IN"}) is not None
    assert detect_geo_mismatch({"country": "IN", "billing_country": "IN"}) is None


def test_failed_chargeback_new_account():
    assert detect_failed_transactions({"failed_transactions": 5}) is not None
    assert detect_previous_chargebacks({"previous_chargebacks": 2}) is not None
    assert detect_new_account_high_amount({"account_age_days": 2, "amount": 2000}) is not None
    assert detect_new_account_high_amount({"account_age_days": 400, "amount": 2000}) is None


def test_assess_score_range_and_factors():
    tx = {
        "amount": 20000,
        "average_customer_amount": 200,
        "transactions_last_1_hour": 9,
        "is_new_device": 1,
        "is_new_ip": 1,
        "country": "US",
        "billing_country": "IN",
        "failed_transactions": 6,
        "account_age_days": 1,
        "previous_chargebacks": 2,
        "ip_address": "8.8.8.8",
    }
    result = assess_transaction(tx, 0.9)
    assert 0 <= result.risk_score <= 100
    assert result.risk_level == "CRITICAL"
    names = {f.name for f in result.risk_factors}
    assert "amount_anomaly" in names
    assert "geographic_mismatch" in names
    assert result.recommended_action in {"HOLD_FOR_REVIEW", "DECLINE"}


def test_low_risk_clean_profile():
    tx = {
        "amount": 100,
        "average_customer_amount": 110,
        "transactions_last_1_hour": 1,
        "is_new_device": 0,
        "is_new_ip": 0,
        "country": "IN",
        "billing_country": "IN",
        "failed_transactions": 0,
        "account_age_days": 500,
        "previous_chargebacks": 0,
    }
    result = assess_transaction(tx, 0.02)
    assert result.risk_level == "LOW"
    assert result.recommended_action == "ALLOW"
    assert collect_risk_factors(tx) == []


def test_demo_rows_have_distinct_rule_profiles():
    demos = {r["transaction_id"]: r for r in demo_rows()}
    low_n = len(collect_risk_factors(demos["DEMO_LOW"]))
    med_n = len(collect_risk_factors(demos["DEMO_MEDIUM"]))
    high_n = len(collect_risk_factors(demos["DEMO_HIGH"]))
    crit_n = len(collect_risk_factors(demos["DEMO_CRITICAL"]))
    assert low_n < med_n < high_n <= crit_n
