from generate_data import demo_rows


def test_dashboard_ok(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"Risk operations dashboard" in res.data


def test_transactions_list_and_filter(client):
    res = client.get("/transactions")
    assert res.status_code == 200
    res = client.get("/transactions?risk_level=CRITICAL")
    assert res.status_code == 200
    res = client.get("/transactions?q=DEMO_LOW")
    assert res.status_code == 200
    assert b"DEMO_LOW" in res.data


def test_investigation_pages(client):
    for tx in demo_rows():
        res = client.get(f"/transaction/{tx['transaction_id']}")
        assert res.status_code == 200
        assert tx["transaction_id"].encode() in res.data


def test_api_json(client):
    res = client.get("/api/transaction/DEMO_HIGH")
    assert res.status_code == 200
    payload = res.get_json()
    assert payload["transaction"]["transaction_id"] == "DEMO_HIGH"
    assert "risk_score" in payload["assessment"]
    assert payload["assessment"]["risk_level"] in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
    assert "risk_factors" in payload["assessment"]


def test_api_missing(client):
    res = client.get("/api/transaction/DOES_NOT_EXIST")
    assert res.status_code == 404


def test_analyst_decision(client):
    res = client.post(
        "/transaction/DEMO_LOW/decision",
        data={"decision": "APPROVE", "notes": "Looks consistent with history."},
        follow_redirects=True,
    )
    assert res.status_code == 200
    api = client.get("/api/transaction/DEMO_LOW").get_json()
    assert api["decision"]["decision"] == "APPROVE"
    assert "consistent" in api["decision"]["notes"]


def test_invalid_decision(client):
    res = client.post(
        "/transaction/DEMO_LOW/decision",
        data={"decision": "DELETE_EVERYTHING", "notes": ""},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Invalid analyst decision" in res.data
