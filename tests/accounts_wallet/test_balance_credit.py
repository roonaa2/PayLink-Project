from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounts_wallet.models import LedgerEntry, User, Wallet


def _wallet_service(session: Session):
    from app.accounts_wallet.service import WalletService

    return WalletService(session)


def test_new_wallet_has_zero_balance(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet = make_wallet(make_user("CUSTOMER"))

    balance = _wallet_service(session).get_balance(wallet.id)

    assert isinstance(balance.available, Decimal)
    assert isinstance(balance.held, Decimal)
    assert balance.available == Decimal("0.00")
    assert balance.held == Decimal("0.00")


def test_topup_increases_available_balance(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet = make_wallet(make_user("CUSTOMER"))
    service = _wallet_service(session)

    service.credit(wallet.id, Decimal("500.00"), "TOPUP", "Test top-up")
    session.commit()

    balance = service.get_balance(wallet.id)
    assert balance.available == Decimal("500.00")
    assert balance.held == Decimal("0.00")


def test_two_credits_add_up(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet = make_wallet(make_user("CUSTOMER"))
    service = _wallet_service(session)

    service.credit(wallet.id, Decimal("100.25"), "TOPUP", "First top-up")
    session.commit()
    service.credit(wallet.id, Decimal("49.75"), "TOPUP", "Second top-up")
    session.commit()

    balance = service.get_balance(wallet.id)
    assert balance.available == Decimal("150.00")
    assert balance.held == Decimal("0.00")


@pytest.mark.parametrize("amount", [Decimal("0.00"), Decimal("-0.01")])
def test_credit_rejects_non_positive_amount(
    session: Session,
    make_user,
    make_wallet,
    amount: Decimal,
) -> None:
    wallet = make_wallet(make_user("CUSTOMER"))
    service = _wallet_service(session)

    with pytest.raises(ValueError):
        service.credit(wallet.id, amount, "TOPUP", "Invalid top-up")


def test_history_is_newest_first(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet = make_wallet(make_user("CUSTOMER"))
    service = _wallet_service(session)

    service.credit(wallet.id, Decimal("10.00"), "TOPUP", "First top-up")
    session.commit()
    service.credit(wallet.id, Decimal("20.00"), "TOPUP", "Second top-up")
    session.commit()

    history = service.history(wallet.id)

    assert [entry.description for entry in history] == [
        "Second top-up",
        "First top-up",
    ]


def test_each_credit_creates_exactly_one_ledger_entry(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet = make_wallet(make_user("CUSTOMER"))
    service = _wallet_service(session)

    before = session.scalar(
        select(func.count()).select_from(LedgerEntry).where(
            LedgerEntry.wallet_id == wallet.id
        )
    )
    service.credit(wallet.id, Decimal("25.00"), "TOPUP", "Single top-up")
    session.commit()
    after = session.scalar(
        select(func.count()).select_from(LedgerEntry).where(
            LedgerEntry.wallet_id == wallet.id
        )
    )

    assert after == before + 1
