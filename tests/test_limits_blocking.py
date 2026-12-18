from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounts_wallet.exceptions import AccountBlocked, LimitExceeded
from app.accounts_wallet.models import (
    Customer,
    Employee,
    LedgerEntry,
    LimitPolicy,
    User,
    Wallet,
)
from app.accounts_wallet.service import WalletService


def _setup_customer_wallet(
    session: Session,
    make_user,
    make_wallet,
    verification_level: str,
    available: Decimal,
) -> tuple[User, Wallet, WalletService]:
    user = make_user("CUSTOMER")
    session.add(
        Customer(
            user_id=user.id,
            verification_level=verification_level,
        )
    )
    session.add(
        LimitPolicy(
            verification_level=verification_level,
            min_single_payment=Decimal("5.00"),
            max_single_payment=Decimal("10000.00"),
            daily_limit=(
                Decimal("5000.00")
                if verification_level == "BASIC"
                else Decimal("30000.00")
            ),
        )
    )
    wallet = make_wallet(user)
    service = WalletService(session)
    service.credit(wallet.id, available, "TOPUP", "Initial balance")
    session.commit()
    return user, wallet, service


def _hold_count(session: Session, wallet_id: UUID) -> int:
    return session.scalar(
        select(func.count())
        .select_from(LedgerEntry)
        .where(
            LedgerEntry.wallet_id == wallet_id,
            LedgerEntry.entry_type == "HOLD",
        )
    )


def _make_support_actor(session: Session, make_user) -> User:
    actor = make_user("EMPLOYEE")
    session.add(Employee(user_id=actor.id, role="SUPPORT"))
    session.commit()
    return actor


def test_amount_below_minimum_raises_limit_exceeded(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    _, wallet, service = _setup_customer_wallet(
        session,
        make_user,
        make_wallet,
        "BASIC",
        Decimal("20000.00"),
    )

    with pytest.raises(LimitExceeded) as error:
        service.hold_funds(wallet.id, Decimal("4.99"), uuid4())

    assert "minimum" in error.value.reason.lower()


def test_amount_above_maximum_raises_limit_exceeded(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    _, wallet, service = _setup_customer_wallet(
        session,
        make_user,
        make_wallet,
        "BASIC",
        Decimal("20000.00"),
    )

    with pytest.raises(LimitExceeded) as error:
        service.hold_funds(wallet.id, Decimal("10000.01"), uuid4())

    assert "maximum" in error.value.reason.lower()


def test_basic_daily_limit_includes_holds_already_made_today(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    _, wallet, service = _setup_customer_wallet(
        session,
        make_user,
        make_wallet,
        "BASIC",
        Decimal("10000.00"),
    )
    service.hold_funds(wallet.id, Decimal("5000.00"), uuid4())
    session.commit()
    before = _hold_count(session, wallet.id)

    with pytest.raises(LimitExceeded) as error:
        service.hold_funds(wallet.id, Decimal("10.00"), uuid4())

    assert "daily" in error.value.reason.lower()
    session.rollback()
    assert _hold_count(session, wallet.id) == before


def test_verified_customer_can_reach_daily_limit(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    _, wallet, service = _setup_customer_wallet(
        session,
        make_user,
        make_wallet,
        "VERIFIED",
        Decimal("30000.00"),
    )
    for amount in (
        Decimal("10000.00"),
        Decimal("10000.00"),
        Decimal("9900.00"),
    ):
        service.hold_funds(wallet.id, amount, uuid4())
        session.commit()

    service.hold_funds(wallet.id, Decimal("100.00"), uuid4())
    session.commit()

    balance = service.get_balance(wallet.id)
    assert balance.available == Decimal("0.00")
    assert balance.held == Decimal("30000.00")


def test_daily_limit_subtracts_released_holds(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    _, wallet, service = _setup_customer_wallet(
        session,
        make_user,
        make_wallet,
        "BASIC",
        Decimal("6000.00"),
    )
    service.hold_funds(wallet.id, Decimal("4000.00"), uuid4())
    session.commit()
    released_payment_id = uuid4()
    service.hold_funds(wallet.id, Decimal("1000.00"), released_payment_id)
    session.commit()
    service.release_hold(released_payment_id)
    session.commit()

    service.hold_funds(wallet.id, Decimal("1000.00"), uuid4())
    session.commit()

    balance = service.get_balance(wallet.id)
    assert balance.available == Decimal("1000.00")
    assert balance.held == Decimal("5000.00")


def test_indefinitely_blocked_user_cannot_hold_funds(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user, wallet, service = _setup_customer_wallet(
        session,
        make_user,
        make_wallet,
        "BASIC",
        Decimal("1000.00"),
    )
    actor = _make_support_actor(session, make_user)
    service.block(user.id, "Support review", actor.id)
    session.commit()
    before = _hold_count(session, wallet.id)

    assert service.is_blocked(user.id)
    with pytest.raises(AccountBlocked):
        service.hold_funds(wallet.id, Decimal("10.00"), uuid4())

    session.rollback()
    assert _hold_count(session, wallet.id) == before


def test_expired_velocity_block_allows_holds_again(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user, wallet, service = _setup_customer_wallet(
        session,
        make_user,
        make_wallet,
        "BASIC",
        Decimal("1000.00"),
    )
    session.add(
        User(
            name="PayLink Fee Income",
            phone="PAYLINK-FEE-INCOME",
            user_type="COMPANY",
            status="ACTIVE",
        )
    )
    session.commit()
    actor = _make_support_actor(session, make_user)
    service.block(
        user.id,
        "Velocity limit",
        actor.id,
        until=datetime.now(UTC)+ timedelta(minutes=10),
    )
    session.commit()
    assert service.is_blocked(user.id)

    user.blocked_until = datetime.now(UTC) - timedelta(seconds=1)
    session.commit()

    assert not service.is_blocked(user.id)
    service.hold_funds(wallet.id, Decimal("10.00"), uuid4())
    session.commit()


def test_unblock_reactivates_user(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user, wallet, service = _setup_customer_wallet(
        session,
        make_user,
        make_wallet,
        "BASIC",
        Decimal("1000.00"),
    )
    actor = _make_support_actor(session, make_user)
    service.block(user.id, "Support review", actor.id)
    session.commit()
    assert service.is_blocked(user.id)

    service.unblock(user.id, actor.id, "Review complete")
    session.commit()

    assert not service.is_blocked(user.id)
    service.hold_funds(wallet.id, Decimal("10.00"), uuid4())
    session.commit()
