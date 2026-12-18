from collections.abc import Callable
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounts_wallet.exceptions import InsufficientFunds, InvalidOperation
from app.accounts_wallet.models import LedgerEntry, User, Wallet
from app.accounts_wallet.service import WalletService


def _funded_wallet(
    session: Session,
    make_user: Callable[[str], User],
    make_wallet: Callable[[User], Wallet],
) -> tuple[Wallet, WalletService]:
    wallet = make_wallet(make_user("CUSTOMER"))
    service = WalletService(session)
    service.credit(wallet.id, Decimal("1000.00"), "TOPUP", "Initial balance")
    session.commit()
    return wallet, service


def _entry_count(session: Session, wallet_id: UUID, entry_type: str) -> int:
    return session.scalar(
        select(func.count())
        .select_from(LedgerEntry)
        .where(
            LedgerEntry.wallet_id == wallet_id,
            LedgerEntry.entry_type == entry_type,
        )
    )


def test_hold_moves_available_funds_to_held(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet, service = _funded_wallet(session, make_user, make_wallet)

    service.hold_funds(wallet.id, Decimal("352.50"), uuid4())
    session.commit()

    balance = service.get_balance(wallet.id)
    assert balance.available == Decimal("647.50")
    assert balance.held == Decimal("352.50")


def test_holding_more_than_available_raises_without_ledger_entry(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet, service = _funded_wallet(session, make_user, make_wallet)
    payment_id = uuid4()
    before = _entry_count(session, wallet.id, "HOLD")

    with pytest.raises(InsufficientFunds):
        service.hold_funds(wallet.id, Decimal("1000.01"), payment_id)

    session.rollback()
    assert _entry_count(session, wallet.id, "HOLD") == before


def test_repeated_hold_returns_existing_entry(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet, service = _funded_wallet(session, make_user, make_wallet)
    payment_id = uuid4()

    first = service.hold_funds(wallet.id, Decimal("352.50"), payment_id)
    session.commit()
    second = service.hold_funds(wallet.id, Decimal("352.50"), payment_id)
    session.commit()

    assert second.id == first.id
    assert _entry_count(session, wallet.id, "HOLD") == 1


def test_releasing_a_hold_twice_creates_one_release_entry(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet, service = _funded_wallet(session, make_user, make_wallet)
    payment_id = uuid4()
    service.hold_funds(wallet.id, Decimal("352.50"), payment_id)
    session.commit()

    service.release_hold(payment_id)
    session.commit()
    service.release_hold(payment_id)
    session.commit()

    balance = service.get_balance(wallet.id)
    assert balance.available == Decimal("1000.00")
    assert balance.held == Decimal("0.00")
    assert _entry_count(session, wallet.id, "RELEASE") == 1


def test_capture_reduces_held_balance_only(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet, service = _funded_wallet(session, make_user, make_wallet)
    payment_id = uuid4()
    service.hold_funds(wallet.id, Decimal("352.50"), payment_id)
    session.commit()

    service.capture_hold(payment_id)
    session.commit()

    balance = service.get_balance(wallet.id)
    assert balance.available == Decimal("647.50")
    assert balance.held == Decimal("0.00")


def test_release_after_capture_raises_invalid_operation(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet, service = _funded_wallet(session, make_user, make_wallet)
    payment_id = uuid4()
    service.hold_funds(wallet.id, Decimal("352.50"), payment_id)
    session.commit()
    service.capture_hold(payment_id)
    session.commit()

    with pytest.raises(InvalidOperation):
        service.release_hold(payment_id)


def test_capture_after_release_raises_invalid_operation(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    wallet, service = _funded_wallet(session, make_user, make_wallet)
    payment_id = uuid4()
    service.hold_funds(wallet.id, Decimal("352.50"), payment_id)
    session.commit()
    service.release_hold(payment_id)
    session.commit()

    with pytest.raises(InvalidOperation):
        service.capture_hold(payment_id)


def test_capture_without_hold_raises_invalid_operation(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    _, service = _funded_wallet(session, make_user, make_wallet)

    with pytest.raises(InvalidOperation):
        service.capture_hold(uuid4())


@pytest.mark.parametrize("amount", [Decimal("0.00"), Decimal("-0.01")])
def test_non_positive_hold_amount_raises_value_error(
    session: Session,
    make_user,
    make_wallet,
    amount: Decimal,
) -> None:
    wallet, service = _funded_wallet(session, make_user, make_wallet)

    with pytest.raises(ValueError):
        service.hold_funds(wallet.id, amount, uuid4())

