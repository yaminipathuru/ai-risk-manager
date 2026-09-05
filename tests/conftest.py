from pathlib import Path

import pytest

from database import init_db, upsert_transaction, get_conn
from generate_data import demo_rows
from app import create_app


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    init_db(path)
    with get_conn(path) as conn:
        for row in demo_rows():
            upsert_transaction(conn, row)
    return path


@pytest.fixture
def app(db_path: Path):
    return create_app(db_path=db_path, score_all=True, load_csv=False)


@pytest.fixture
def client(app):
    return app.test_client()
