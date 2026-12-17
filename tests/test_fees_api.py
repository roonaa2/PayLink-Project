from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_quote_returns_fee_and_total():
    response = client.get("/fees/quote?biller=topupnet&category=mobile&amount=100")
    assert response.status_code == 200
    assert response.json() == {"fee": "1.50", "total": "101.50"}


def test_unknown_category_is_refused():
    response = client.get("/fees/quote?biller=x&category=gas&amount=100")
    assert response.status_code == 422