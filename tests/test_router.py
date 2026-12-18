from collections.abc import Iterator
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.accounts_wallet.models import AuditRecord, Customer, Employee, Wallet
from app.accounts_wallet.service import WalletService
from app.database import get_session
from app.main import app


@pytest.fixture
def client(test_engine: Engine) -> Iterator[TestClient]:
    def override_get_session() -> Iterator[Session]:
        with Session(test_engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.mark.parametrize("source", ["SIMULATED_CARD", "AGENT_CASH"])
def test_top_up_and_wallet_reads(
    client: TestClient,
    session: Session,
    make_user,
    make_wallet,
    source: str,
) -> None:
    wallet = make_wallet(make_user("CUSTOMER"))

    response = client.post(
        f"/wallets/{wallet.id}/top-up",
        json={"amount": "125.50", "source": source},
    )

    assert response.status_code == 201
    assert Decimal(response.json()["available_delta"]) == Decimal("125.50")
    assert response.json()["entry_type"] == "TOPUP"

    balance_response = client.get(f"/wallets/{wallet.id}")
    assert balance_response.status_code == 200
    assert Decimal(balance_response.json()["available"]) == Decimal("125.50")
    assert Decimal(balance_response.json()["held"]) == Decimal("0.00")

    transactions_response = client.get(
        f"/wallets/{wallet.id}/transactions"
    )
    assert transactions_response.status_code == 200
    assert len(transactions_response.json()) == 1
    assert transactions_response.json()[0]["description"] == f"Top-up via {source}"

    session.expire_all()
    assert WalletService(session).get_balance(wallet.id).available == Decimal("125.50")


def test_wallet_routes_return_404_for_missing_wallet(client: TestClient) -> None:
    wallet_id = uuid4()

    assert client.get(f"/wallets/{wallet_id}").status_code == 404
    assert client.get(f"/wallets/{wallet_id}/transactions").status_code == 404
    assert client.post(
        f"/wallets/{wallet_id}/top-up",
        json={"amount": "10.00", "source": "AGENT_CASH"},
    ).status_code == 404


def test_block_and_unblock_routes(
    client: TestClient,
    session: Session,
    make_user,
) -> None:
    user = make_user("CUSTOMER")
    actor = make_user("EMPLOYEE")
    session.add(Employee(user_id=actor.id, role="SUPPORT"))
    session.commit()

    block_response = client.post(
        f"/users/{user.id}/block",
        json={"reason": "Support review", "actor_id": str(actor.id)},
    )
    assert block_response.status_code == 200
    assert block_response.json()["blocked"] is True
    assert WalletService(session).is_blocked(user.id)

    unblock_response = client.post(
        f"/users/{user.id}/unblock",
        json={"actor_id": str(actor.id), "reason": "Review complete"},
    )
    assert unblock_response.status_code == 200
    assert unblock_response.json()["blocked"] is False
    assert not WalletService(session).is_blocked(user.id)


def test_user_routes_return_404_for_missing_user(
    client: TestClient,
    make_user,
) -> None:
    actor = make_user("EMPLOYEE")
    user_id = uuid4()
    body = {"reason": "Support review", "actor_id": str(actor.id)}

    assert client.post(f"/users/{user_id}/block", json=body).status_code == 404
    assert client.post(
        f"/users/{user_id}/unblock",
        json={"actor_id": str(actor.id), "reason": "No such user"},
    ).status_code == 404


def test_accounts_wallet_routes_have_documentation_summaries(
    client: TestClient,
) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    expected_summaries = {
        ("/wallets/{wallet_id}", "get"): "Get wallet balance",
        ("/wallets/{wallet_id}/transactions", "get"): "List wallet transactions",
        ("/wallets/{wallet_id}/top-up", "post"): "Top up wallet",
        ("/users/{user_id}/block", "post"): "Block user",
        ("/users/{user_id}/unblock", "post"): "Unblock user",
    }
    for (path, method), summary in expected_summaries.items():
        assert paths[path][method]["summary"] == summary


def test_registration_creates_basic_customer_and_admin_can_upgrade(
    client: TestClient,
    session: Session,
    make_user,
) -> None:
    actor = make_user("EMPLOYEE")
    session.add(Employee(user_id=actor.id, role="ADMIN"))
    session.commit()

    registration = client.post(
        "/users/register",
        json={"name": "New Customer", "phone": "new-customer-001"},
    )
    assert registration.status_code == 201
    account = registration.json()
    assert account["verification_level"] == "BASIC"

    customer_id = account["user_id"]
    wallet = session.get(Wallet, account["wallet_id"])
    customer = session.get(Customer, customer_id)
    assert wallet is not None
    assert customer is not None
    assert customer.verification_level == "BASIC"

    upgrade = client.post(
        f"/users/{customer_id}/upgrade",
        json={"actor_id": str(actor.id)},
    )
    assert upgrade.status_code == 200
    assert upgrade.json()["verification_level"] == "VERIFIED"
    session.expire_all()
    assert session.get(Customer, customer_id).verification_level == "VERIFIED"
    assert session.scalar(
        select(AuditRecord).where(
            AuditRecord.target_ref == customer_id,
            AuditRecord.action == "CUSTOMER_VERIFIED",
        )
    ) is not None


def test_block_and_unblock_routes_reject_non_support_actor(
    client: TestClient,
    make_user,
) -> None:
    target = make_user("CUSTOMER")
    actor = make_user("CUSTOMER")

    response = client.post(
        f"/users/{target.id}/block",
        json={"reason": "Support review", "actor_id": str(actor.id)},
    )
    unblock_response = client.post(
        f"/users/{target.id}/unblock",
        json={"actor_id": str(actor.id), "reason": "Unauthorized"},
    )

    assert response.status_code == 403
    assert unblock_response.status_code == 403
