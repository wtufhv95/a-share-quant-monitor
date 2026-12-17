from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Configure isolated temporary SQLite database and test credentials before importing app modules
_TEST_TMP_DIR = tempfile.mkdtemp(prefix="quant_monitor_test_")
os.environ["DATA_DIR"] = _TEST_TMP_DIR
os.environ["DB_PATH"] = str(Path(_TEST_TMP_DIR) / "test_quant_monitor.db")
os.environ["ADMIN_PASSWORD"] = "test_secret_pwd"
os.environ["JWT_SECRET"] = "test_jwt_secret_key_for_unit_tests_32bytes"
os.environ["DISABLE_SCHEDULER"] = "1"
os.environ["CUSTOM_PROXY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services import kline_provider, quote_provider  # noqa: E402


@pytest.fixture(autouse=True)
def reset_db_and_caches():
    Base.metadata.drop_all(bind=engine)
    init_db()
    quote_provider._batch_cache.clear()
    quote_provider._em_circuit_cache.clear()
    kline_provider.clear_kline_cache()
    yield


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"password": "test_secret_pwd"})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
