"""Flask merchant risk dashboard and investigation workflow."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for

import database as db
from fraud_detector import load_bundle, predict_fraud_probability
from generate_data import generate_transactions
from investigation_agent import investigate
from models import DATA_PATH, DB_PATH, MODEL_PATH
from risk_engine import assess_transaction

load_dotenv()

VALID_DECISIONS = {"APPROVE", "HOLD", "DECLINE", "MARK_AS_FRAUD", "MARK_AS_LEGITIMATE"}


def _ensure_csv() -> None:
    if not DATA_PATH.exists():
        DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        generate_transactions().to_csv(DATA_PATH, index=False)


def score_unassessed(bundle, db_path) -> int:
    already = db.assessed_ids(db_path)
    scored = 0
    for tx_id in db.all_transaction_ids(db_path):
        if tx_id in already:
            continue
        tx = db.get_transaction(tx_id, db_path)
        if not tx:
            continue
        proba = predict_fraud_probability(tx, bundle)
        result = assess_transaction(tx, proba).to_dict()
        db.save_assessment(tx_id, result, db_path)
        scored += 1
    return scored


def ensure_investigation(transaction_id: str, db_path) -> dict:
    existing = db.get_latest_investigation(transaction_id, db_path)
    if existing:
        return existing
    tx = db.get_transaction(transaction_id, db_path)
    assessment = db.get_latest_assessment(transaction_id, db_path)
    if not tx or not assessment:
        return {}
    inv = investigate(tx, assessment)
    db.save_investigation(transaction_id, inv, db_path)
    return db.get_latest_investigation(transaction_id, db_path) or inv


def create_app(
    db_path: Path | str | None = None,
    score_all: bool = True,
    load_csv: bool = True,
) -> Flask:
    app = Flask(__name__)
    app.secret_key = os.getenv("FLASK_SECRET_KEY", "merchant-risk-agent-dev")
    path = Path(db_path or DB_PATH)
    app.config["DB_PATH"] = path

    @app.context_processor
    def inject_globals():
        return {"valid_decisions": sorted(VALID_DECISIONS)}

    def bootstrap():
        db.init_db(path)
        if load_csv:
            _ensure_csv()
            if not db.all_transaction_ids(path):
                db.load_transactions_from_csv(DATA_PATH, path)
        if score_all:
            if not MODEL_PATH.exists():
                raise RuntimeError("Trained model missing. Run python train_model.py")
            bundle = load_bundle()
            score_unassessed(bundle, path)

    with app.app_context():
        bootstrap()

    @app.route("/")
    def dashboard():
        stats = db.dashboard_stats(path)
        recent = db.list_transactions(path, limit=12)
        return render_template("dashboard.html", stats=stats, recent=recent)

    @app.route("/transactions")
    def transactions():
        risk_level = request.args.get("risk_level") or None
        decision = request.args.get("decision") or None
        search = request.args.get("q") or None
        rows = db.list_transactions(
            path,
            risk_level=risk_level,
            decision=decision,
            search=search,
            limit=300,
        )
        stats = db.dashboard_stats(path)
        return render_template(
            "transactions.html",
            rows=rows,
            stats=stats,
            risk_level=risk_level or "",
            decision=decision or "",
            search=search or "",
        )

    @app.route("/transaction/<transaction_id>")
    def transaction_detail(transaction_id: str):
        tx = db.get_transaction(transaction_id, path)
        if not tx:
            abort(404)
        assessment = db.get_latest_assessment(transaction_id, path)
        if not assessment:
            bundle = load_bundle()
            proba = predict_fraud_probability(tx, bundle)
            result = assess_transaction(tx, proba).to_dict()
            db.save_assessment(transaction_id, result, path)
            assessment = db.get_latest_assessment(transaction_id, path)
        investigation = ensure_investigation(transaction_id, path)
        history = db.customer_history(tx["customer_id"], exclude_id=transaction_id, db_path=path)
        decision = db.get_latest_decision(transaction_id, path)
        return render_template(
            "investigation.html",
            tx=tx,
            assessment=assessment,
            investigation=investigation,
            history=history,
            decision=decision,
        )

    @app.route("/transaction/<transaction_id>/decision", methods=["POST"])
    def transaction_decision(transaction_id: str):
        tx = db.get_transaction(transaction_id, path)
        if not tx:
            abort(404)
        decision = (request.form.get("decision") or "").upper().strip()
        notes = (request.form.get("notes") or "").strip()
        if decision not in VALID_DECISIONS:
            flash("Invalid analyst decision.", "danger")
            return redirect(url_for("transaction_detail", transaction_id=transaction_id))
        db.save_decision(transaction_id, decision, notes, path)
        flash(f"Decision saved: {decision}", "success")
        return redirect(url_for("transaction_detail", transaction_id=transaction_id))

    @app.route("/api/transaction/<transaction_id>")
    def api_transaction(transaction_id: str):
        tx = db.get_transaction(transaction_id, path)
        if not tx:
            return jsonify({"error": "not_found"}), 404
        assessment = db.get_latest_assessment(transaction_id, path)
        if not assessment:
            bundle = load_bundle()
            proba = predict_fraud_probability(tx, bundle)
            result = assess_transaction(tx, proba).to_dict()
            db.save_assessment(transaction_id, result, path)
            assessment = db.get_latest_assessment(transaction_id, path)
        investigation = db.get_latest_investigation(transaction_id, path)
        decision = db.get_latest_decision(transaction_id, path)
        return jsonify(
            {
                "transaction": tx,
                "assessment": assessment,
                "investigation": investigation,
                "decision": decision,
            }
        )

    return app


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    application = create_app()
    application.run(host="127.0.0.1", port=port, debug=debug)
