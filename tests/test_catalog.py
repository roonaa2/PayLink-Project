import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.biller_catalog import models  # noqa: F401
from app.database import Base, get_db
from app.main import app

BILLER = {
    "code": "electroco",
    "name": "ElectroCo",
    "category": "electricity",
    "min_amount": "5.00",
    "max_amount": "10000.00",
    "fields": ["meter_number"],
}


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)

    def test_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_customer_sees_biller_and_its_fields(client):
    assert client.post("/billers", json=BILLER).status_code == 201
    assert client.get("/billers").json()[0]["fields"] == ["meter_number"]


def test_admin_edits_biller(client):
    client.post("/billers", json=BILLER)
    data = {**BILLER, "name": "ElectroCo Egypt"}
    assert client.put("/billers/electroco", json=data).json()["name"] == "ElectroCo Egypt"


def test_disabled_biller_is_hidden(client):
    client.post("/billers", json=BILLER)
    client.post("/billers/electroco/disable")
    assert client.get("/billers").json() == []


def test_duplicate_code_is_refused(client):
    client.post("/billers", json=BILLER)
    assert client.post("/billers", json=BILLER).status_code == 409


def test_min_above_max_is_refused(client):
    data = {**BILLER, "min_amount": "100.00", "max_amount": "50.00"}
    assert client.post("/billers", json=data).status_code == 422