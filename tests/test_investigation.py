from investigation_agent import investigate


def test_fallback_investigation_shape():
    tx = {
        "transaction_id": "TXN_TEST",
        "customer_id": "CUST_1",
        "amount": 100,
        "country": "IN",
        "billing_country": "IN",
        "is_new_device": 0,
        "is_new_ip": 0,
        "account_age_days": 400,
        "previous_chargebacks": 0,
    }
    assessment = {
        "risk_score": 12,
        "risk_level": "LOW",
        "fraud_probability": 0.04,
        "risk_factors": [],
        "recommended_action": "ALLOW",
        "action_reason": "Low risk.",
    }
    result = investigate(tx, assessment)
    assert result["source"] in {"fallback", "gemini"}
    assert result["summary"]
    assert isinstance(result["suspicious_indicators"], list)
    assert isinstance(result["benign_indicators"], list)
    assert result["action_explanation"]
