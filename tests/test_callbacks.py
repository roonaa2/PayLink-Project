import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.biller_integration.callbacks import CallbackStore, create_callback_router
from app.main import app as main_app


def test_callback_is_recorded_only_once(tmp_path):
    store = CallbackStore(str(tmp_path / "callbacks.db"))
    assert store.reserve_once("evt-1", "pay-1", "success") is True
    assert store.reserve_once("evt-1", "pay-1", "success") is False


def test_in_memory_callback_store_persists_across_calls():
    store = CallbackStore(":memory:")
    assert store.reserve_once("evt-mem", "pay-mem", "success") is True
    assert store.reserve_once("evt-mem", "pay-mem", "success") is False


def test_hard_case_6_duplicate_callback_invokes_payment_handler_once(tmp_path, caplog):
    store = CallbackStore(str(tmp_path / "callbacks.db"))
    calls = []

    async def handler(**kwargs):
        calls.append(kwargs)

    app = FastAPI()
    app.include_router(create_callback_router(store, handler))
    client = TestClient(app)
    body = {"event_id": "evt-1", "client_reference": "pay-1", "status": "success"}

    with caplog.at_level(logging.WARNING):
        first = client.post("/callbacks/topupnet", json=body)
        second = client.post("/callbacks/topupnet", json=body)

    assert first.status_code == 200 and first.json()["duplicate"] is False
    assert second.status_code == 200 and second.json()["duplicate"] is True
    assert len(calls) == 1
    assert "Duplicate TopUpNet callback ignored" in caplog.text


def test_callback_can_be_retried_if_payment_handler_fails(tmp_path):
    store = CallbackStore(str(tmp_path / "callbacks.db"))
    calls = 0

    async def handler(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("temporary failure")

    app = FastAPI()
    app.include_router(create_callback_router(store, handler))
    client = TestClient(app)
    body = {"event_id": "evt-2", "client_reference": "pay-2", "status": "success"}
    assert client.post("/callbacks/topupnet", json=body).status_code == 503
    assert client.post("/callbacks/topupnet", json=body).status_code == 200
    assert calls == 2


def test_same_payment_callback_with_new_event_id_is_still_ignored(tmp_path):
    store = CallbackStore(str(tmp_path / "callbacks.db"))
    assert store.reserve_once("evt-1", "pay-1", "success") is True
    # Provider redelivery may use a fresh event ID; one terminal callback per payment.
    assert store.reserve_once("evt-2", "pay-1", "success") is False


def test_main_app_exposes_health_and_topupnet_callback():
    client = TestClient(main_app)
    assert client.get("/health").json() == {"status": "ok"}
    body = {"event_id": "evt-main-1", "client_reference": "pay-main-1", "status": "success"}
    first = client.post("/callbacks/topupnet", json=body)
    second = client.post("/callbacks/topupnet", json=body)
    assert first.status_code == 200 and first.json()["duplicate"] is False
    assert second.status_code == 200 and second.json()["duplicate"] is True
