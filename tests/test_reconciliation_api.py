from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_reconciliation_endpoint_reports_differences():
    body = {
        "records": {"P1": "350.00", "P2": "100.00", "P3": "200.00"},
        "settlement_csv": "reference,amount\nP1,350.00\nP2,90.00\nP9,50.00\n",
    }
    response = client.post("/reconciliation", json=body)
    assert response.status_code == 200
    assert response.json() == {
        "missing_in_file": ["P3"],
        "missing_in_paylink": ["P9"],
        "amount_mismatch": [{"reference": "P2", "paylink": "100.00", "biller": "90.00"}],
    }


def test_bad_settlement_file_is_refused():
    body = {"records": {}, "settlement_csv": "wrong,header\nP1,1\n"}
    assert client.post("/reconciliation", json=body).status_code == 422


def test_daily_totals_endpoint_counts_completed_payments_only():
    payments = [
        {"date": "2026-12-17", "status": "completed", "amount": "350.00", "fee": "2.50"},
        {"date": "2026-12-17", "status": "failed", "amount": "500.00", "fee": "2.50"},
    ]
    response = client.post("/reconciliation/daily-totals", json=payments)
    assert response.json() == {"2026-12-17": {"count": 1, "amount": "350.00", "fees": "2.50"}}
