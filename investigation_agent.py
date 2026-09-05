"""Gemini-backed investigation with a deterministic rule-based fallback."""

from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()

SYSTEM_INSTRUCTIONS = (
    "You are a payments risk investigator for a merchant. "
    "Use ONLY the supplied transaction evidence, risk score, risk level, and risk factors. "
    "Do not invent facts. Do not change or contradict the numerical risk score or risk level. "
    "Return JSON with keys: summary, suspicious_indicators (list of strings), "
    "benign_indicators (list of strings), action_explanation (string)."
)


def _fallback_investigation(tx: dict[str, Any], assessment: dict[str, Any]) -> dict[str, Any]:
    factors = assessment.get("risk_factors") or []
    suspicious = [f.get("reason") or f.get("name", "") for f in factors if f.get("name") != "ml_fraud_probability"]
    if not suspicious and assessment.get("risk_level") in {"HIGH", "CRITICAL"}:
        suspicious = ["Model fraud probability is elevated relative to typical legitimate traffic."]
    benign: list[str] = []
    if not tx.get("is_new_device"):
        benign.append("Transaction used a previously seen device.")
    if not tx.get("is_new_ip"):
        benign.append("IP address is consistent with prior activity.")
    if str(tx.get("country")) == str(tx.get("billing_country")):
        benign.append("Transaction country matches billing country.")
    if int(tx.get("previous_chargebacks") or 0) == 0:
        benign.append("No previous chargebacks on this customer.")
    if int(tx.get("account_age_days") or 0) >= 90:
        benign.append(f"Account is established ({tx.get('account_age_days')} days).")
    if not suspicious:
        suspicious = ["No rule-based fraud signals fired."]
        benign.append("Profile looks consistent with historical spending.")

    action = assessment.get("recommended_action", "ALLOW")
    summary = (
        f"Transaction {tx.get('transaction_id')} scored {assessment.get('risk_score')} "
        f"({assessment.get('risk_level')}) with model fraud probability "
        f"{float(assessment.get('fraud_probability') or 0):.1%}. "
        f"Recommended action is {action}."
    )
    explanation = assessment.get("action_reason") or (
        f"Action {action} follows the risk-level policy for {assessment.get('risk_level')}."
    )
    return {
        "summary": summary,
        "suspicious_indicators": suspicious,
        "benign_indicators": benign,
        "action_explanation": explanation,
        "source": "fallback",
    }


def _parse_gemini_json(text: str) -> dict[str, Any] | None:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict):
        return None
    return data


def investigate_with_gemini(tx: dict[str, Any], assessment: dict[str, Any]) -> dict[str, Any] | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        import google.generativeai as genai
    except ImportError:
        return None
    try:
        genai.configure(api_key=api_key)
        model_name = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        model = genai.GenerativeModel(model_name)
        payload = {
            "transaction": {
                k: tx.get(k)
                for k in [
                    "transaction_id",
                    "customer_id",
                    "amount",
                    "timestamp",
                    "payment_method",
                    "country",
                    "billing_country",
                    "device_id",
                    "ip_address",
                    "account_age_days",
                    "previous_transactions",
                    "failed_transactions",
                    "previous_chargebacks",
                    "average_customer_amount",
                    "transactions_last_1_hour",
                    "is_new_device",
                    "is_new_ip",
                ]
            },
            "risk_score": assessment.get("risk_score"),
            "risk_level": assessment.get("risk_level"),
            "fraud_probability": assessment.get("fraud_probability"),
            "risk_factors": assessment.get("risk_factors"),
            "recommended_action": assessment.get("recommended_action"),
        }
        prompt = (
            SYSTEM_INSTRUCTIONS
            + "\n\nEvidence JSON:\n"
            + json.dumps(payload, default=str)
            + "\n\nRespond with JSON only."
        )
        response = model.generate_content(prompt)
        parsed = _parse_gemini_json(getattr(response, "text", "") or "")
        if not parsed:
            return None
        return {
            "summary": str(parsed.get("summary") or ""),
            "suspicious_indicators": list(parsed.get("suspicious_indicators") or []),
            "benign_indicators": list(parsed.get("benign_indicators") or []),
            "action_explanation": str(parsed.get("action_explanation") or assessment.get("action_reason") or ""),
            "source": "gemini",
        }
    except Exception:
        return None


def investigate(tx: dict[str, Any], assessment: dict[str, Any]) -> dict[str, Any]:
    gemini = investigate_with_gemini(tx, assessment)
    if gemini and gemini.get("summary"):
        return gemini
    return _fallback_investigation(tx, assessment)
