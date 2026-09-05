# Merchant Risk Agent

AI-powered transaction fraud detection and investigation.

Independent FinTech/AI **portfolio** project prepared for a Razorpay AI Builder internship application. It uses **synthetic** payment data only. It does **not** connect to Razorpay, does not use production credentials, and does not claim to reproduce Razorpay systems.

## Problem

Merchants need more than a binary fraud flag. Operations teams need:

- a **0–100 risk score** and a **risk level**
- **explainable** reasons (why this payment looks risky)
- a **recommended action** (allow, monitor, step-up, hold, decline)
- an **investigation memo** and an **analyst decision trail**

## Objective

Build a small, fully runnable Windows-friendly system that:

1. Generates a realistic synthetic ledger  
2. Trains real scikit-learn models and reports **measured** metrics  
3. Combines ML probability with risk rules  
4. Serves a professional Flask dashboard and investigation workflow  
5. Works **without** Gemini via a rule-based fallback  

## Solution

**Transaction → feature engineering → ML fraud detection + risk rules → risk score (0–100) → risk level → explainable factors → AI investigation → recommended action → analyst decision → SQLite audit record**

## Architecture

| Piece | Role |
| --- | --- |
| `generate_data.py` | Synthetic CSV (`data/transactions.csv`) |
| `train_model.py` | Logistic Regression vs Random Forest; saves the winner |
| `fraud_detector.py` | Feature matrix + `predict_proba` |
| `risk_engine.py` | Rules, 0–100 score, recommended action |
| `investigation_agent.py` | Gemini (optional) or fallback memo |
| `database.py` | SQLite: transactions, assessments, factors, investigations, decisions |
| `app.py` | Flask UI + JSON API |

```text
merchant_risk_agent/
├── app.py
├── database.py
├── models.py
├── fraud_detector.py
├── risk_engine.py
├── investigation_agent.py
├── generate_data.py
├── train_model.py
├── requirements.txt
├── .env.example
├── data/transactions.csv
├── model/fraud_model.pkl
├── templates/
├── static/
├── tests/
└── presentation/create_presentation.py
```

## ML approach

- Features: amount, account age, prior volume, failures, chargebacks, customer average, 1-hour velocity, new device/IP, geo mismatch, amount/average ratio, payment-method one-hots.
- Models: **Logistic Regression** (scaled, `class_weight=balanced`) and **Random Forest** (`class_weight=balanced`).
- Split: stratified **75% / 25%**, `random_state=42`. Demo IDs (`DEMO_*`) are excluded from train/test so they cannot leak into metrics.
- Selection: higher **F1**, then **ROC-AUC**.
- Threshold for Accuracy / Precision / Recall / F1: **0.50**.

### Actual ML results

Run `python train_model.py` to refresh. Values below are copied from `model/metrics.json` after training (do not edit by hand):

<!-- METRICS:START -->
Held-out test set: **1,500** rows (from **6,000** non-demo training rows; fraud rate ≈ **12.0%**). Threshold **0.50**.

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC |
| --- | ---: | ---: | ---: | ---: | ---: |
| Logistic Regression | 0.927 | 0.630 | 0.944 | 0.756 | 0.981 |
| **Random Forest (selected)** | **0.969** | **0.815** | **0.956** | **0.880** | **0.994** |

These figures are produced by scikit-learn on synthetic labels that are generated from overlapping features, so they are **optimistic versus live payments**. They are not invented by hand.
<!-- METRICS:END -->

## Fraud rules

| Rule | Fires when |
| --- | --- |
| Amount anomaly | Amount ≥ 2.5× customer average **or** amount ≥ 8,000 |
| High velocity | `transactions_last_1_hour` ≥ 5 |
| New device / new IP | Flags set on the transaction |
| Geographic mismatch | `country` ≠ `billing_country` |
| Failed transactions | `failed_transactions` ≥ 3 |
| New account + high amount | Account age &lt; 14 days **and** amount ≥ 800 |
| Previous chargebacks | `previous_chargebacks` ≥ 1 |

## Risk scoring

`score = min(100, 30 × P(fraud) + sum(rule contributions))`

| Score | Level | Recommended action |
| --- | --- | --- |
| 0–29 | LOW | ALLOW |
| 30–59 | MEDIUM | ALLOW_WITH_MONITORING |
| 60–79 | HIGH | STEP_UP_AUTHENTICATION |
| 80–100 | CRITICAL | HOLD_FOR_REVIEW, or **DECLINE** if score ≥ 90 or chargebacks fired |

## Explainability

Every assessment stores named **risk factors** with a **reason** string and a **contribution** (points toward the 0–100 score). The investigation page charts those contributions. The ML term is included when `30 × P(fraud) ≥ 8`.

## AI investigation

`investigation_agent.py`:

- If `GEMINI_API_KEY` is set, Gemini returns JSON: summary, suspicious indicators, benign indicators, action explanation.
- Gemini is instructed to use **only** supplied evidence and **not** to change the numerical score or level.
- If the key is absent or the call fails, a **fallback** memo is generated from the same evidence so the product still runs.

Copy `.env.example` to `.env` to add a key. **Never commit API keys.**

## Installation (Windows)

```powershell
cd "C:\Users\p. yamini devi\Desktop\merchant_risk_agent"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Running

```powershell
python generate_data.py
python train_model.py
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

| Route | Purpose |
| --- | --- |
| `/` | Dashboard |
| `/transactions` | Filterable list |
| `/transaction/<id>` | Investigation |
| `/transaction/<id>/decision` | POST analyst decision |
| `/api/transaction/<id>` | JSON risk payload |

## Testing

```powershell
python -m pytest -q
```

Coverage includes risk bands, rules, recommended actions, ML probabilities, demo band separation, and Flask/API paths.

## Demo transactions

| ID | Intent |
| --- | --- |
| `DEMO_LOW` | Established account, matching geo, known device/IP |
| `DEMO_MEDIUM` | New device + new IP + elevated amount |
| `DEMO_HIGH` | Geo mismatch, velocity, failures, high amount |
| `DEMO_CRITICAL` | New account, chargebacks, stacked high-risk signals |

After scoring (Random Forest + rules, measured on this machine):

| ID | Typical band | Notes |
| --- | --- | --- |
| `DEMO_LOW` | LOW | Known device/IP, matched geo, normal amount |
| `DEMO_MEDIUM` | MEDIUM | New device + new IP + amount anomaly |
| `DEMO_HIGH` | HIGH | Geo mismatch, velocity, failures, high amount |
| `DEMO_CRITICAL` | CRITICAL | New account, chargebacks, stacked signals |

Open `/transaction/DEMO_LOW` (and the other three IDs) to inspect factors.

## Presentation

```powershell
python presentation/create_presentation.py
```

Output: `presentation/Merchant_Risk_Agent_Presentation.pptx`

## Limitations

- Labels and traffic patterns are **synthetic**, not production chargeback outcomes. Test metrics (especially ROC-AUC) look strong because the label is generated from the same family of signals the model sees.
- Rules and ML weights are a teaching design, not a calibrated loss model for a live acquirer.
- Gemini quality depends on the configured model and can fail; fallback is always available.
- SQLite + in-process scoring is for a laptop demo, not a high-throughput payment switch.

## Future scope

- Merchant-authorized historical labels and probability calibration  
- Graph features (shared devices / IPs)  
- Analyst decisions as feedback for retraining  
- Streaming ingestion and case-management SLAs  

## License / use

Portfolio / educational use. Synthetic data only.
