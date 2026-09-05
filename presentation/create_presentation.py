"""Build a 10-slide portfolio deck from real training metrics (never invented)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from models import METRICS_PATH, MODEL_PATH  # noqa: E402

NAVY = RGBColor(11, 18, 32)
TEAL = RGBColor(46, 196, 182)
WHITE = RGBColor(232, 238, 252)
MUTED = RGBColor(154, 168, 199)
GOLD = RGBColor(255, 199, 94)
OUT = Path(__file__).resolve().parent / "Merchant_Risk_Agent_Presentation.pptx"


def _load_metrics() -> dict:
    if METRICS_PATH.exists():
        return json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    return {}


def _fmt(metrics: dict | None) -> str:
    if not metrics:
        return "Train the model to populate metrics (python train_model.py)."
    return (
        f"Accuracy {metrics['accuracy']:.3f}  |  Precision {metrics['precision']:.3f}  |  "
        f"Recall {metrics['recall']:.3f}  |  F1 {metrics['f1']:.3f}  |  ROC-AUC {metrics['roc_auc']:.3f}"
    )


def _set_run(paragraph, text, size=18, bold=False, color=WHITE):
    paragraph.clear()
    run = paragraph.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = "Calibri"


def _add_bg(slide, prs):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = NAVY
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), prs.slide_width, Inches(0.12))
    bar.fill.solid()
    bar.fill.fore_color.rgb = TEAL
    bar.line.fill.background()


def _title_box(slide, text, top=0.35, size=32):
    box = slide.shapes.add_textbox(Inches(0.5), Inches(top), Inches(12.3), Inches(0.7))
    tf = box.text_frame
    tf.word_wrap = True
    _set_run(tf.paragraphs[0], text, size=size, bold=True, color=WHITE)
    return box


def _body(slide, lines, top=1.15, size=18):
    box = slide.shapes.add_textbox(Inches(0.55), Inches(top), Inches(12.3), Inches(5.6))
    tf = box.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(10)
        _set_run(p, line, size=size, color=WHITE if not line.startswith("  ") else MUTED)
    return box


def build() -> Path:
    metrics = _load_metrics()
    selected = metrics.get("selected_model", "not trained yet")
    selected_m = metrics.get("selected_metrics") or {}
    lr = metrics.get("logistic_regression") or {}
    rf = metrics.get("random_forest") or {}
    n_rows = metrics.get("n_rows", "—")
    n_test = metrics.get("n_test", "—")

    demo_lines = []
    try:
        from fraud_detector import load_bundle, predict_fraud_probability
        from generate_data import demo_rows
        from risk_engine import assess_transaction

        if MODEL_PATH.exists():
            bundle = load_bundle()
            for tx in demo_rows():
                r = assess_transaction(tx, predict_fraud_probability(tx, bundle))
                demo_lines.append(
                    f"{tx['transaction_id']}: score {r.risk_score:.0f} · {r.risk_level} · {r.recommended_action}"
                )
    except Exception as exc:
        demo_lines = [f"Demo scores unavailable until the model is trained ({exc})."]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # 1 Title
    s = prs.slides.add_slide(blank)
    _add_bg(s, prs)
    _title_box(s, "Merchant Risk Agent", top=2.2, size=40)
    _body(
        s,
        [
            "AI-powered transaction fraud detection and investigation",
            "Independent FinTech / AI portfolio project for a Razorpay AI Builder internship application",
            "Synthetic data only — not a Razorpay production system",
            "Python · Flask · SQLite · scikit-learn · optional Gemini",
        ],
        top=3.1,
        size=20,
    )

    # 2 Problem
    s = prs.slides.add_slide(blank)
    _add_bg(s, prs)
    _title_box(s, "Problem")
    _body(
        s,
        [
            "Merchants lose revenue to fraud, chargebacks, and false declines at the same time.",
            "A raw “fraud / not fraud” label is not enough for operations teams.",
            "Analysts need a 0–100 risk score, a clear reason for each signal, and a recommended action.",
            "High-risk payments still need a review trail: investigation notes and an analyst decision.",
        ],
    )

    # 3 Solution
    s = prs.slides.add_slide(blank)
    _add_bg(s, prs)
    _title_box(s, "Solution")
    _body(
        s,
        [
            "Ingest a transaction → engineer features → ML fraud probability + deterministic risk rules.",
            "Blend both into a 0–100 score and a risk band: LOW / MEDIUM / HIGH / CRITICAL.",
            "Map the band to an action: ALLOW, monitor, step-up authentication, hold, or decline.",
            "Generate an investigation memo (Gemini when configured, otherwise a rule-based fallback).",
            "Persist assessments, factors, investigations, and analyst decisions in SQLite.",
        ],
    )

    # 4 Architecture
    s = prs.slides.add_slide(blank)
    _add_bg(s, prs)
    _title_box(s, "Architecture")
    _body(
        s,
        [
            "generate_data.py → data/transactions.csv (synthetic ledger, 6,000+ rows including demos)",
            "train_model.py → Logistic Regression vs Random Forest → model/fraud_model.pkl",
            "fraud_detector.py + risk_engine.py → probability, rules, explainable contributions",
            "investigation_agent.py → Gemini JSON memo or fallback (never mutates the score)",
            "database.py (SQLite) ← Flask app.py → dashboard, queue, investigation, JSON API",
        ],
    )

    # 5 Features
    s = prs.slides.add_slide(blank)
    _add_bg(s, prs)
    _title_box(s, "Fraud detection features")
    _body(
        s,
        [
            "Amount vs customer average (amount anomaly) and payment-method encoding",
            "Velocity: transactions in the last hour",
            "New device and new IP flags",
            "Geographic mismatch (transaction country vs billing country)",
            "Failed payments, previous chargebacks, new-account + high amount",
            "Account age, prior transaction count — used by both the model and the rules",
        ],
    )

    # 6 ML
    s = prs.slides.add_slide(blank)
    _add_bg(s, prs)
    _title_box(s, "ML model and actual results")
    _body(
        s,
        [
            f"Training rows: {n_rows}  ·  held-out test rows: {n_test}  ·  stratified 75/25 split",
            f"Selected model: {selected.replace('_', ' ')} (higher F1, then ROC-AUC)",
            f"Selected  {_fmt(selected_m)}",
            f"Logistic Regression  {_fmt(lr) if lr else '—'}",
            f"Random Forest  {_fmt(rf) if rf else '—'}",
            "Metrics are computed by scikit-learn on the test set — they are not hand-written.",
            "Threshold used for Accuracy/Precision/Recall/F1: 0.50 on fraud probability.",
        ],
        size=16,
    )

    # 7 Scoring
    s = prs.slides.add_slide(blank)
    _add_bg(s, prs)
    _title_box(s, "Risk scoring and explainability")
    _body(
        s,
        [
            "Final score = min(100, 30 × ML probability + rule contributions).",
            "Bands: 0–29 LOW · 30–59 MEDIUM · 60–79 HIGH · 80–100 CRITICAL.",
            "Each fired rule stores a human-readable reason and a numeric contribution.",
            "The UI lists factors with a contribution bar so an analyst can challenge the score.",
            "Recommended action is a policy on top of the score (critical + chargebacks → DECLINE).",
        ],
    )

    # 8 Investigation
    s = prs.slides.add_slide(blank)
    _add_bg(s, prs)
    _title_box(s, "AI investigation")
    _body(
        s,
        [
            "If GEMINI_API_KEY is set, Gemini writes summary, suspicious indicators, benign indicators,",
            "and an explanation of the recommended action — using only supplied evidence.",
            "The model is instructed not to change the numerical risk score or risk level.",
            "If the key is missing or the API fails, a deterministic fallback still produces a full memo.",
            "Analyst actions (APPROVE, HOLD, DECLINE, MARK_AS_FRAUD, MARK_AS_LEGITIMATE) are stored in SQLite.",
        ],
    )

    # 9 Demo
    s = prs.slides.add_slide(blank)
    _add_bg(s, prs)
    _title_box(s, "Dashboard and demo transactions")
    _body(
        s,
        [
            "Dashboard: volume, amount, LOW/MEDIUM/HIGH/CRITICAL counts, suspicious count, Chart.js mix.",
            "Queue filters by risk level and analyst decision. Investigation page is the working surface.",
            "Seeded demo IDs (designed for clearly different bands):",
            *([f"  {line}" for line in demo_lines] or ["  Run train_model.py then this script again."]),
            "Start: python generate_data.py && python train_model.py && python app.py",
        ],
        size=16,
    )

    # 10 Future
    s = prs.slides.add_slide(blank)
    _add_bg(s, prs)
    _title_box(s, "Future scope")
    _body(
        s,
        [
            "Replace synthetic labels with merchant-authorized historical outcomes (not public APIs).",
            "Calibrate probability and add precision-recall operating points for different MCC risk.",
            "Graph features: shared devices, IPs, and beneficiaries across merchants.",
            "Human-in-the-loop feedback: analyst decisions as additional training labels.",
            "Stream scoring (queue) and case management SLAs for HIGH/CRITICAL holds.",
        ],
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print(f"Wrote {OUT}")
    return OUT


if __name__ == "__main__":
    build()
