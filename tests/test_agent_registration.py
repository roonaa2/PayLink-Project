"""An agent (a shop) gets an account and a wallet, so commission has somewhere to go (FR-17)."""
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.accounts_wallet.models import Agent, Wallet
from app.database import get_session
from app.main import app


@pytest.fixture
def client(test_engine: Engine) -> Iterator[TestClient]:
    def override_get_session() -> Iterator[Session]:
        with Session(test_engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_session, None)


def test_registering_an_agent_creates_the_agent_and_a_wallet(client, session):
    body = {"name": "Mona", "phone": "01000000077", "shop_name": "Mona's shop"}
    response = client.post("/agents/register", json=body)

    assert response.status_code == 201
    agent = session.get(Agent, response.json()["user_id"])
    assert agent.shop_name == "Mona's shop"
    assert session.get(Wallet, response.json()["wallet_id"]).user_id == agent.user_id


def test_the_same_phone_cannot_register_twice(client):
    body = {"name": "Mona", "phone": "01000000078", "shop_name": "Shop"}
    assert client.post("/agents/register", json=body).status_code == 201
    assert client.post("/agents/register", json=body).status_code == 409
