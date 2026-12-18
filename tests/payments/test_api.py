"""The REST endpoints, called over HTTP with the fakes behind them."""
import uuid
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.biller_integration.callbacks import CallbackStore, create_callback_router
from app.biller_integration.errors import BillerRejected, BillerTimeout
from app.biller_integration.models import PaymentStatus
from app.payments.errors import PaymentError
from app.payments.integrations import callback_handler
from app.payments.router import payment_error_handler, router


@pytest.fixture
def client(paylink):
    app = FastAPI()
    app.include_router(router)
    app.add_exception_handler(PaymentError, payment_error_handler)
    app.include_router(
        create_callback_router(CallbackStore(":memory:"), callback_handler(paylink.service))
    )
    app.state.payment_service = paylink.service
    app.state.refund_service = paylink.refunds
    return TestClient(app)


def pay(client, key="K1", **changes):
    body = {
        "customer_id": str(uuid.UUID(int=1)),
        "biller_code": "ELECTROCO",
        "account_ref": "METER-1",
        "amount": "350.00",
    } | changes
    return client.post("/payments", json=body, headers={"Idempotency-Key": key})


def inquire(client, **changes):
    body = {"biller_code": "ELECTROCO", "account_ref": "METER-1"} | changes
    return client.post("/payments/inquiry", json=body)


def test_inquiry_shows_amount_fee_and_total_and_creates_no_payment(client):
    quote = inquire(client).json()
    assert (quote["amount"], quote["fee"], quote["total"]) == ("350.00", "2.50", "352.50")
    assert client.get("/payments").json() == []


def test_inquiry_errors(client, paylink):
    assert inquire(client, biller_code="NOPE").status_code == 404
    paylink.biller.answers = [BillerRejected("no such meter")]
    assert inquire(client).json()["detail"] == "bill not found"
    paylink.biller.answers = [BillerTimeout("slow")]
    response = inquire(client)
    assert (response.status_code, response.json()["detail"]) == (503, "biller unavailable")


def test_pay_then_read_it_with_its_history(client):
    paid = pay(client).json()
    assert paid["message"] == "Payment completed"
    payment = client.get(f"/payments/{paid['payment']['reference']}").json()
    assert payment["total"] == "352.50"
    states = [change["to_state"] for change in payment["history"]]
    assert states == ["INITIATED", "FUNDS_HELD", "SENT_TO_BILLER", "COMPLETED"]


def test_repeat_and_conflict(client, paylink):
    first, again = pay(client), pay(client)
    assert again.json()["payment"]["reference"] == first.json()["payment"]["reference"]
    assert len(paylink.biller.payments) == 1
    assert pay(client, amount="100.00").status_code == 409


def test_bad_requests_are_refused(client):
    assert pay(client, amount="-1").status_code == 422
    assert pay(client, amount="1.005").status_code == 422
    assert client.post("/payments", json={}).status_code == 422
    assert client.get("/payments/PL-NOPE").status_code == 404


def test_slow_biller_says_processing(client, paylink):
    paylink.biller.answers = [BillerTimeout("slow")]
    paid = pay(client).json()
    assert paid["message"] == "Your payment is being processed"
    assert paid["payment"]["state"] == "UNKNOWN"


def test_search(client):
    reference = pay(client).json()["payment"]["reference"]
    pay(client, key="K2", customer_id=str(uuid.UUID(int=2)))

    def found(query):
        return [payment["reference"] for payment in client.get(f"/payments?{query}").json()]

    assert len(found("")) == 2
    assert found(f"reference={reference[:10].lower()}") == [reference]
    assert found(f"customer_id={uuid.UUID(int=1)}") == [reference]
    assert found("state=UNKNOWN") == []
    assert found("reference=%25") == []  # A % is a plain character, not "match everything".


def test_callback_completes_the_payment_only_once(client, paylink):
    paylink.biller.answers = [PaymentStatus.ACCEPTED]
    reference = pay(client).json()["payment"]["reference"]
    body = {"event_id": "E1", "client_reference": reference, "status": "success"}
    assert client.post("/callbacks/topupnet", json=body).json()["duplicate"] is False
    assert client.post("/callbacks/topupnet", json=body).json()["duplicate"] is True
    payment = client.get(f"/payments/{reference}").json()
    assert [change["to_state"] for change in payment["history"]].count("COMPLETED") == 1
    assert paylink.wallet.available == Decimal("647.50")


def test_refund_moves_money_only_after_approval(client, paylink):
    url = f"/payments/{pay(client).json()['payment']['reference']}"
    asked = client.post(f"{url}/refund-request", json={"reason": "paid by mistake"})
    assert (asked.status_code, asked.json()["status"]) == (201, "PENDING")
    assert paylink.wallet.available == Decimal("647.50")

    decision = {"approve": True, "reason": "checked with the biller"}
    assert client.post(f"{url}/refund-decision", json=decision).json()["status"] == "APPROVED"
    assert paylink.wallet.available == Decimal("997.50")  # The amount, without the fee.
    assert client.post(f"{url}/refund-decision", json=decision).status_code == 409
    assert paylink.wallet.available == Decimal("997.50")
    assert client.get(url).json()["state"] == "COMPLETED"


def test_rejected_refund_moves_no_money_and_gives_the_reason(client, paylink):
    url = f"/payments/{pay(client).json()['payment']['reference']}"
    client.post(f"{url}/refund-request", json={"reason": "changed my mind"})
    decision = {"approve": False, "reason": "bill already settled"}
    assert client.post(f"{url}/refund-decision", json=decision).json()["status"] == "REJECTED"
    assert paylink.wallet.available == Decimal("647.50")
    assert "bill already settled" in paylink.events[-1].status


def test_only_a_completed_payment_can_be_refunded(client, paylink):
    paylink.biller.answers = [BillerTimeout("slow")]
    url = f"/payments/{pay(client).json()['payment']['reference']}"
    assert client.post(f"{url}/refund-request", json={"reason": "mistake"}).status_code == 409
