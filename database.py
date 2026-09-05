"""SQLite persistence for transactions, assessments, investigations, and analyst decisions."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

from models import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
    transaction_id TEXT PRIMARY KEY,
    customer_id TEXT,
    amount REAL,
    timestamp TEXT,
    payment_method TEXT,
    country TEXT,
    billing_country TEXT,
    device_id TEXT,
    ip_address TEXT,
    account_age_days INTEGER,
    previous_transactions INTEGER,
    failed_transactions INTEGER,
    previous_chargebacks INTEGER,
    average_customer_amount REAL,
    transactions_last_1_hour INTEGER,
    is_new_device INTEGER,
    is_new_ip INTEGER,
    is_fraud INTEGER
);

CREATE TABLE IF NOT EXISTS risk_assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id TEXT NOT NULL,
    risk_score REAL,
    risk_level TEXT,
    fraud_probability REAL,
    recommended_action TEXT,
    action_reason TEXT,
    created_at TEXT,
    FOREIGN KEY (transaction_id) REFERENCES transactions(transaction_id)
);

CREATE TABLE IF NOT EXISTS risk_factors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_id INTEGER NOT NULL,
    factor_name TEXT,
    reason TEXT,
    contribution REAL,
    FOREIGN KEY (assessment_id) REFERENCES risk_assessments(id)
);

CREATE TABLE IF NOT EXISTS investigations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id TEXT NOT NULL,
    summary TEXT,
    suspicious_indicators TEXT,
    benign_indicators TEXT,
    action_explanation TEXT,
    source TEXT,
    created_at TEXT,
    FOREIGN KEY (transaction_id) REFERENCES transactions(transaction_id)
);

CREATE TABLE IF NOT EXISTS analyst_decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    notes TEXT,
    created_at TEXT,
    FOREIGN KEY (transaction_id) REFERENCES transactions(transaction_id)
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@contextmanager
def get_conn(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    path = Path(db_path or DB_PATH)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(SCHEMA)


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)


def upsert_transaction(conn: sqlite3.Connection, tx: dict[str, Any]) -> None:
    cols = [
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
        "is_fraud",
    ]
    values = [tx.get(c) for c in cols]
    placeholders = ",".join("?" for _ in cols)
    assignments = ",".join(f"{c}=excluded.{c}" for c in cols if c != "transaction_id")
    conn.execute(
        f"INSERT INTO transactions ({','.join(cols)}) VALUES ({placeholders}) "
        f"ON CONFLICT(transaction_id) DO UPDATE SET {assignments}",
        values,
    )


def load_transactions_from_csv(csv_path: Path | str, db_path: Path | str | None = None) -> int:
    init_db(db_path)
    df = pd.read_csv(csv_path)
    records = df.to_dict(orient="records")
    with get_conn(db_path) as conn:
        for rec in records:
            upsert_transaction(conn, rec)
    return len(records)


def get_transaction(transaction_id: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM transactions WHERE transaction_id = ?",
            (transaction_id,),
        ).fetchone()
        return row_to_dict(row)


def list_transactions(
    db_path: Path | str | None = None,
    risk_level: str | None = None,
    decision: str | None = None,
    limit: int = 250,
    offset: int = 0,
    search: str | None = None,
) -> list[dict[str, Any]]:
    query = """
        SELECT t.*,
               a.risk_score, a.risk_level, a.fraud_probability, a.recommended_action,
               d.decision AS analyst_decision, d.notes AS analyst_notes, d.created_at AS decision_at
        FROM transactions t
        LEFT JOIN risk_assessments a ON a.id = (
            SELECT id FROM risk_assessments WHERE transaction_id = t.transaction_id ORDER BY id DESC LIMIT 1
        )
        LEFT JOIN analyst_decisions d ON d.id = (
            SELECT id FROM analyst_decisions WHERE transaction_id = t.transaction_id ORDER BY id DESC LIMIT 1
        )
        WHERE 1=1
    """
    params: list[Any] = []
    if risk_level:
        query += " AND a.risk_level = ?"
        params.append(risk_level)
    if decision:
        if decision == "UNREVIEWED":
            query += " AND d.decision IS NULL"
        else:
            query += " AND d.decision = ?"
            params.append(decision)
    if search:
        query += " AND (t.transaction_id LIKE ? OR t.customer_id LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    query += " ORDER BY t.timestamp DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    with get_conn(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def save_assessment(transaction_id: str, assessment: dict[str, Any], db_path: Path | str | None = None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO risk_assessments (
                transaction_id, risk_score, risk_level, fraud_probability,
                recommended_action, action_reason, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                transaction_id,
                assessment["risk_score"],
                assessment["risk_level"],
                assessment["fraud_probability"],
                assessment.get("recommended_action"),
                assessment.get("action_reason"),
                utc_now(),
            ),
        )
        assessment_id = int(cur.lastrowid)
        for factor in assessment.get("risk_factors") or []:
            conn.execute(
                """
                INSERT INTO risk_factors (assessment_id, factor_name, reason, contribution)
                VALUES (?, ?, ?, ?)
                """,
                (
                    assessment_id,
                    factor.get("name"),
                    factor.get("reason"),
                    factor.get("contribution"),
                ),
            )
        return assessment_id


def get_latest_assessment(transaction_id: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT * FROM risk_assessments
            WHERE transaction_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (transaction_id,),
        ).fetchone()
        if row is None:
            return None
        data = dict(row)
        factors = conn.execute(
            "SELECT factor_name AS name, reason, contribution FROM risk_factors WHERE assessment_id = ?",
            (data["id"],),
        ).fetchall()
        data["risk_factors"] = [dict(f) for f in factors]
        return data


def save_investigation(transaction_id: str, investigation: dict[str, Any], db_path: Path | str | None = None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO investigations (
                transaction_id, summary, suspicious_indicators, benign_indicators,
                action_explanation, source, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                transaction_id,
                investigation.get("summary"),
                json.dumps(investigation.get("suspicious_indicators") or []),
                json.dumps(investigation.get("benign_indicators") or []),
                investigation.get("action_explanation"),
                investigation.get("source"),
                utc_now(),
            ),
        )
        return int(cur.lastrowid)


def get_latest_investigation(transaction_id: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT * FROM investigations
            WHERE transaction_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (transaction_id,),
        ).fetchone()
        if row is None:
            return None
        data = dict(row)
        try:
            data["suspicious_indicators"] = json.loads(data["suspicious_indicators"] or "[]")
        except json.JSONDecodeError:
            data["suspicious_indicators"] = []
        try:
            data["benign_indicators"] = json.loads(data["benign_indicators"] or "[]")
        except json.JSONDecodeError:
            data["benign_indicators"] = []
        return data


def save_decision(transaction_id: str, decision: str, notes: str = "", db_path: Path | str | None = None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO analyst_decisions (transaction_id, decision, notes, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (transaction_id, decision, notes, utc_now()),
        )
        return int(cur.lastrowid)


def get_latest_decision(transaction_id: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT * FROM analyst_decisions
            WHERE transaction_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (transaction_id,),
        ).fetchone()
        return row_to_dict(row)


def customer_history(customer_id: str, exclude_id: str | None = None, db_path: Path | str | None = None, limit: int = 15) -> list[dict[str, Any]]:
    query = """
        SELECT t.transaction_id, t.amount, t.timestamp, t.country,
               a.risk_score, a.risk_level
        FROM transactions t
        LEFT JOIN risk_assessments a ON a.id = (
            SELECT id FROM risk_assessments WHERE transaction_id = t.transaction_id ORDER BY id DESC LIMIT 1
        )
        WHERE t.customer_id = ?
    """
    params: list[Any] = [customer_id]
    if exclude_id:
        query += " AND t.transaction_id != ?"
        params.append(exclude_id)
    query += " ORDER BY t.timestamp DESC LIMIT ?"
    params.append(limit)
    with get_conn(db_path) as conn:
        return [dict(r) for r in conn.execute(query, params).fetchall()]


def dashboard_stats(db_path: Path | str | None = None) -> dict[str, Any]:
    with get_conn(db_path) as conn:
        totals = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(amount), 0) AS amount FROM transactions"
        ).fetchone()
        levels = conn.execute(
            """
            SELECT a.risk_level, COUNT(*) AS n
            FROM risk_assessments a
            INNER JOIN (
                SELECT transaction_id, MAX(id) AS max_id
                FROM risk_assessments
                GROUP BY transaction_id
            ) latest ON a.id = latest.max_id
            GROUP BY a.risk_level
            """
        ).fetchall()
        suspicious = conn.execute(
            """
            SELECT COUNT(*) AS n
            FROM risk_assessments a
            INNER JOIN (
                SELECT transaction_id, MAX(id) AS max_id
                FROM risk_assessments
                GROUP BY transaction_id
            ) latest ON a.id = latest.max_id
            WHERE a.risk_level IN ('HIGH', 'CRITICAL')
            """
        ).fetchone()
        pending = conn.execute(
            """
            SELECT COUNT(*) AS n
            FROM transactions t
            LEFT JOIN analyst_decisions d ON d.id = (
                SELECT id FROM analyst_decisions WHERE transaction_id = t.transaction_id ORDER BY id DESC LIMIT 1
            )
            JOIN risk_assessments a ON a.id = (
                SELECT id FROM risk_assessments WHERE transaction_id = t.transaction_id ORDER BY id DESC LIMIT 1
            )
            WHERE a.risk_level IN ('HIGH', 'CRITICAL') AND d.decision IS NULL
            """
        ).fetchone()
    level_counts = {k: 0 for k in ("LOW", "MEDIUM", "HIGH", "CRITICAL")}
    for row in levels:
        if row["risk_level"] in level_counts:
            level_counts[row["risk_level"]] = int(row["n"])
    return {
        "total_transactions": int(totals["n"]),
        "total_amount": float(totals["amount"]),
        "levels": level_counts,
        "suspicious": int(suspicious["n"]),
        "pending_review": int(pending["n"]),
    }


def assessed_ids(db_path: Path | str | None = None) -> set[str]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT DISTINCT transaction_id FROM risk_assessments").fetchall()
        return {r["transaction_id"] for r in rows}


def all_transaction_ids(db_path: Path | str | None = None) -> list[str]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT transaction_id FROM transactions").fetchall()
        return [r["transaction_id"] for r in rows]
