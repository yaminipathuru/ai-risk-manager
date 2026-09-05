"""Generate synthetic merchant transactions with realistic legitimate and fraud patterns."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from models import DATA_DIR, DATA_PATH, PAYMENT_METHODS

COUNTRIES = ["IN", "US", "GB", "SG", "AE", "AU", "DE", "CA"]
SEED = 42


def _ip(rng: random.Random) -> str:
    return ".".join(str(rng.randint(1, 254)) for _ in range(4))


def _device(rng: random.Random, prefix: str = "dev") -> str:
    return f"{prefix}_{rng.randint(100000, 999999)}"


def demo_rows() -> list[dict]:
    """Four labeled demo transactions designed to land in distinct risk bands."""
    base_ts = datetime(2026, 8, 15, 10, 0, 0)
    return [
        {
            "transaction_id": "DEMO_LOW",
            "customer_id": "CUST_DEMO_LOW",
            "amount": 420.50,
            "timestamp": (base_ts - timedelta(hours=2)).isoformat(),
            "payment_method": "upi",
            "country": "IN",
            "billing_country": "IN",
            "device_id": "dev_known_low",
            "ip_address": "49.36.12.18",
            "account_age_days": 842,
            "previous_transactions": 186,
            "failed_transactions": 0,
            "previous_chargebacks": 0,
            "average_customer_amount": 390.0,
            "transactions_last_1_hour": 1,
            "is_new_device": 0,
            "is_new_ip": 0,
            "is_fraud": 0,
        },
        {
            "transaction_id": "DEMO_MEDIUM",
            "customer_id": "CUST_DEMO_MED",
            "amount": 1850.00,
            "timestamp": (base_ts - timedelta(hours=1)).isoformat(),
            "payment_method": "card",
            "country": "IN",
            "billing_country": "IN",
            "device_id": "dev_new_med",
            "ip_address": "103.21.8.44",
            "account_age_days": 210,
            "previous_transactions": 24,
            "failed_transactions": 1,
            "previous_chargebacks": 0,
            "average_customer_amount": 620.0,
            "transactions_last_1_hour": 3,
            "is_new_device": 1,
            "is_new_ip": 1,
            "is_fraud": 0,
        },
        {
            "transaction_id": "DEMO_HIGH",
            "customer_id": "CUST_DEMO_HIGH",
            "amount": 6400.00,
            "timestamp": (base_ts - timedelta(minutes=40)).isoformat(),
            "payment_method": "card",
            "country": "AE",
            "billing_country": "IN",
            "device_id": "dev_high_known",
            "ip_address": "185.22.11.90",
            "account_age_days": 95,
            "previous_transactions": 11,
            "failed_transactions": 4,
            "previous_chargebacks": 0,
            "average_customer_amount": 980.0,
            "transactions_last_1_hour": 7,
            "is_new_device": 0,
            "is_new_ip": 1,
            "is_fraud": 1,
        },
        {
            "transaction_id": "DEMO_CRITICAL",
            "customer_id": "CUST_DEMO_CRIT",
            "amount": 28500.00,
            "timestamp": base_ts.isoformat(),
            "payment_method": "card",
            "country": "US",
            "billing_country": "IN",
            "device_id": "dev_brand_new_crit",
            "ip_address": "91.44.12.201",
            "account_age_days": 3,
            "previous_transactions": 1,
            "failed_transactions": 7,
            "previous_chargebacks": 3,
            "average_customer_amount": 540.0,
            "transactions_last_1_hour": 11,
            "is_new_device": 1,
            "is_new_ip": 1,
            "is_fraud": 1,
        },
    ]


def generate_transactions(n: int = 6000, seed: int = SEED) -> pd.DataFrame:
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)

    n_customers = 900
    customers = [f"CUST_{i:05d}" for i in range(1, n_customers + 1)]
    customer_profile = {}
    for cid in customers:
        country = rng.choices(COUNTRIES, weights=[55, 12, 6, 6, 6, 5, 5, 5], k=1)[0]
        avg_amt = float(np.clip(np_rng.lognormal(mean=5.8, sigma=0.55), 80, 8000))
        age = int(np_rng.integers(5, 1800))
        prev = int(max(0, np_rng.normal(age / 8, 20)))
        customer_profile[cid] = {
            "country": country,
            "avg": avg_amt,
            "age": age,
            "prev": prev,
            "device": _device(rng, "dev"),
            "ip": _ip(rng),
            "failed": int(max(0, np_rng.poisson(0.4))),
            "cb": 1 if rng.random() < 0.04 else 0,
        }

    start = datetime(2026, 1, 1)
    rows: list[dict] = []
    fraud_rate = 0.12

    for i in range(n):
        cid = rng.choice(customers)
        profile = customer_profile[cid]
        is_fraud = 1 if rng.random() < fraud_rate else 0
        ts = start + timedelta(minutes=int(np_rng.integers(0, 60 * 24 * 200)))
        payment = rng.choices(PAYMENT_METHODS, weights=[40, 35, 10, 10, 5], k=1)[0]

        amount = float(np.clip(np_rng.lognormal(np.log(profile["avg"]), 0.35), 20, 20000))
        country = profile["country"]
        billing = profile["country"]
        device = profile["device"]
        ip = profile["ip"]
        is_new_device = 0
        is_new_ip = 0
        velocity = int(np_rng.integers(1, 4))
        failed = profile["failed"]
        chargebacks = profile["cb"]
        age = profile["age"]
        prev = profile["prev"]

        if is_fraud:
            pattern = rng.choices(
                [
                    "amount",
                    "velocity",
                    "new_endpoint",
                    "geo",
                    "failed",
                    "new_account",
                    "chargeback",
                    "combo",
                ],
                weights=[14, 14, 14, 12, 10, 12, 8, 16],
                k=1,
            )[0]
            if pattern in ("amount", "combo"):
                amount = float(profile["avg"] * rng.uniform(3.5, 9.0) + rng.uniform(400, 4000))
            if pattern in ("velocity", "combo"):
                velocity = int(rng.randint(6, 14))
            if pattern in ("new_endpoint", "combo"):
                is_new_device = 1
                is_new_ip = 1
                device = _device(rng, "dev_new")
                ip = _ip(rng)
            if pattern in ("geo", "combo"):
                country = rng.choice([c for c in COUNTRIES if c != billing] or ["US"])
            if pattern in ("failed", "combo"):
                failed = int(rng.randint(3, 10))
            if pattern in ("new_account", "combo"):
                age = int(rng.randint(0, 10))
                prev = int(rng.randint(0, 3))
                amount = max(amount, float(rng.uniform(1200, 18000)))
            if pattern in ("chargeback", "combo"):
                chargebacks = int(rng.randint(1, 4))
            if rng.random() < 0.35:
                is_new_ip = 1
                ip = _ip(rng)
        else:
            if rng.random() < 0.06:
                is_new_device = 1
                device = _device(rng, "dev_new")
            if rng.random() < 0.07:
                is_new_ip = 1
                ip = _ip(rng)
            if rng.random() < 0.03:
                country = rng.choice([c for c in COUNTRIES if c != billing] or ["SG"])
            if rng.random() < 0.04:
                velocity = int(rng.randint(4, 6))
            if rng.random() < 0.05:
                amount = float(profile["avg"] * rng.uniform(2.2, 3.2))

        rows.append(
            {
                "transaction_id": f"TXN_{i + 1:06d}",
                "customer_id": cid,
                "amount": round(amount, 2),
                "timestamp": ts.isoformat(),
                "payment_method": payment,
                "country": country,
                "billing_country": billing,
                "device_id": device,
                "ip_address": ip,
                "account_age_days": int(age),
                "previous_transactions": int(prev),
                "failed_transactions": int(failed),
                "previous_chargebacks": int(chargebacks),
                "average_customer_amount": round(float(profile["avg"]), 2),
                "transactions_last_1_hour": int(velocity),
                "is_new_device": int(is_new_device),
                "is_new_ip": int(is_new_ip),
                "is_fraud": int(is_fraud),
            }
        )

    df = pd.DataFrame(rows)
    demo = pd.DataFrame(demo_rows())
    df = pd.concat([df, demo], ignore_index=True)
    return df


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df = generate_transactions()
    df.to_csv(DATA_PATH, index=False)
    fraud = int(df["is_fraud"].sum())
    print(f"Wrote {len(df)} transactions to {DATA_PATH}")
    print(f"Fraud labels: {fraud} ({100 * fraud / len(df):.2f}%)")
    print("Demo IDs:", ", ".join(demo_rows()[i]["transaction_id"] for i in range(4)))


if __name__ == "__main__":
    main()
