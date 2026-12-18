"""Sending a settlement file goes through the message broker (brief: Reconciliation, event-driven)."""
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.payments.service import PaymentRecord
from app.reconciliation import router as reconciliation_router
from app.reconciliation.models import ReconciliationReport

FILE = "reference,amount\nPL-1,350.00\n"


@pytest.fixture
def client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[ReconciliationReport.__table__])
    sessions = sessionmaker(engine, expire_on_commit=False)

    def test_db():
        with sessions() as db:
            yield db

    published = []
    monkeypatch.setattr(reconciliation_router, "publish_settlement", published.append)
    app.dependency_overrides[get_db] = test_db
    test_client = TestClient(app)
    test_client.published = published
    yield test_client
    app.dependency_overrides.clear()


def send(client, csv=FILE):
    body = {"biller_code": "ELECTROCO", "date": "2026-12-18", "settlement_csv": csv}
    return client.post("/reconciliation/settlements", json=body)


def test_a_settlement_is_saved_and_sent_to_the_broker(client):
    response = send(client)
    assert response.status_code == 202
    report_id = response.json()["report_id"]
    assert client.published == [report_id]
    report = client.get(f"/reconciliation/reports/{report_id}").json()
    assert (report["status"], report["biller_code"], report["settlement_date"]) == (
        "PENDING", "ELECTROCO", "2026-12-18"
    )


def test_a_file_without_reference_and_amount_is_refused_before_the_broker(client):
    assert send(client, "wrong,header\nPL-1,1\n").status_code == 422
    assert client.published == []


def test_broker_down_answers_503_and_marks_the_report_failed(client, monkeypatch):
    def broker_down(report_id):
        raise ConnectionError("no broker")

    monkeypatch.setattr(reconciliation_router, "publish_settlement", broker_down)
    response = send(client)
    assert response.status_code == 503
    report = client.get(f"/reconciliation/reports/{response.json()['report_id']}").json()
    assert report["status"] == "FAILED"


def test_unknown_report_is_404(client):
    assert client.get("/reconciliation/reports/999").status_code == 404


def test_daily_totals_come_from_the_real_payments(client, monkeypatch):
    class Payments:
        def records_for_day(self, day, biller_code=None):
            assert day == date(2026, 12, 18)
            return [
                PaymentRecord("PL-1", "ELECTROCO", Decimal("350.00"), Decimal("2.50"), "COMPLETED"),
                PaymentRecord("PL-2", "AQUACO", Decimal("500.00"), Decimal("2.50"), "REFUNDED"),
            ]

    monkeypatch.setattr(app.state, "payment_service", Payments(), raising=False)
    response = client.get("/reconciliation/daily-totals?day=2026-12-18")
    assert response.json() == {
        "2026-12-18": {"count": 1, "amount": "350.00", "fees": "2.50"}
    }
