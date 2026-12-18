import json
import shutil

import pytest
from fastapi.testclient import TestClient

from app.fees.router import get_config_path
from app.main import app


@pytest.fixture
def client(tmp_path):
    path = tmp_path / "config.json"
    shutil.copy("app/fees/config.json", path)
    app.dependency_overrides[get_config_path] = lambda: path
    yield TestClient(app), path
    app.dependency_overrides.clear()


def test_admin_changes_a_fee_without_redeploy(client):
    api, path = client
    config = api.get("/fees/config").json()
    config["rules"]["electricity"]["fee"] = "3.00"
    assert api.put("/fees/config", json=config).status_code == 200
    quote = api.get("/fees/quote?biller=x&category=electricity&amount=100")
    assert quote.json() == {"fee": "3.00", "total": "103.00"}
    assert json.loads(path.read_text())["rules"]["electricity"]["fee"] == "3.00"


def test_invalid_config_is_refused_and_not_saved(client):
    api, path = client
    before = path.read_text()
    config = api.get("/fees/config").json()
    config["rules"]["mobile"]["type"] = "magic"
    assert api.put("/fees/config", json=config).status_code == 422
    assert path.read_text() == before
