from fraud_detector import load_bundle, predict_fraud_probability, predict_label
from generate_data import demo_rows
from models import MODEL_PATH
from risk_engine import assess_transaction


def test_model_file_exists():
    assert MODEL_PATH.exists()


def test_prediction_is_probability():
    bundle = load_bundle()
    tx = demo_rows()[0]
    p = predict_fraud_probability(tx, bundle)
    assert 0.0 <= p <= 1.0
    label = predict_label(tx, bundle)
    assert label in (0, 1)


def test_demo_risk_levels_are_distinct():
    bundle = load_bundle()
    levels = []
    scores = []
    for tx in demo_rows():
        proba = predict_fraud_probability(tx, bundle)
        result = assess_transaction(tx, proba)
        levels.append(result.risk_level)
        scores.append(result.risk_score)
    assert levels[0] == "LOW"
    assert levels[1] == "MEDIUM"
    assert levels[2] == "HIGH"
    assert levels[3] == "CRITICAL"
    assert scores == sorted(scores)
