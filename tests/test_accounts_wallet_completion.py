from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounts_wallet.exceptions import (
    AccountBlocked,
    LimitExceeded,
    PermissionDenied,
)
from app.accounts_wallet.models import (
    AuditRecord,
    Customer,
    Employee,
    LimitPolicy,
    User,
    Wallet,
)
from app.accounts_wallet.service import WalletService


def test_credit_creates_audit_record(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user = make_user("CUSTOMER")
    wallet = make_wallet(user)

    entry = WalletService(session).credit(
        wallet.id,
        Decimal("25.00"),
        "TOPUP",
        "Test top-up",
    )
    session.commit()

    record = session.scalar(
        select(AuditRecord).where(AuditRecord.target_ref == str(entry.id))
    )
    assert record is not None
    assert record.actor_id == user.id
    assert record.action == "LEDGER_TOPUP"
    assert record.reason == "Test top-up"


def test_hold_release_and_capture_each_create_audit_records(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user = make_user("CUSTOMER")
    wallet = make_wallet(user)
    service = WalletService(session)
    service.credit(wallet.id, Decimal("100.00"), "TOPUP", "Initial balance")
    session.commit()

    released_payment_id = uuid4()
    captured_payment_id = uuid4()
    released_hold = service.hold_funds(
        wallet.id, Decimal("20.00"), released_payment_id
    )
    released = service.release_hold(released_payment_id)
    captured_hold = service.hold_funds(
        wallet.id, Decimal("30.00"), captured_payment_id
    )
    captured = service.capture_hold(captured_payment_id)
    session.commit()

    entry_ids = {released_hold.id, released.id, captured_hold.id, captured.id}
    records = session.scalars(
        select(AuditRecord).where(
            AuditRecord.target_ref.in_([str(entry_id) for entry_id in entry_ids])
        )
    ).all()
    assert len(records) == 4
    assert {record.actor_id for record in records} == {user.id}
    assert {record.action for record in records} == {
        "LEDGER_HOLD",
        "LEDGER_RELEASE",
        "LEDGER_CAPTURE",
    }


def test_refund_credits_the_captured_amount_once(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user = make_user("CUSTOMER")
    wallet = make_wallet(user)
    service = WalletService(session)
    service.credit(wallet.id, Decimal("100.00"), "TOPUP", "Initial balance")
    session.commit()

    payment_id = uuid4()
    service.hold_funds(wallet.id, Decimal("25.50"), payment_id)
    session.commit()
    service.capture_hold(payment_id)
    session.commit()

    refund = service.refund(payment_id)
    session.commit()
    duplicate_refund = service.refund(payment_id)
    session.commit()

    balance = service.get_balance(wallet.id)
    assert refund.id == duplicate_refund.id
    assert refund.entry_type == "REFUND"
    assert refund.available_delta == Decimal("25.50")
    assert balance.available == Decimal("100.00")
    assert balance.held == Decimal("0.00")
    assert session.scalar(
        select(AuditRecord).where(AuditRecord.target_ref == str(refund.id))
    ) is not None


def test_sixth_hold_within_sixty_seconds_blocks_user(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user = make_user("CUSTOMER")
    wallet = make_wallet(user)
    service = WalletService(session)
    service.credit(wallet.id, Decimal("100.00"), "TOPUP", "Initial balance")
    session.commit()

    for _ in range(5):
        service.hold_funds(wallet.id, Decimal("1.00"), uuid4())
        session.commit()

    with pytest.raises(AccountBlocked):
        service.hold_funds(wallet.id, Decimal("1.00"), uuid4())
    session.commit()

    session.refresh(user)
    assert user.status == "BLOCKED"
    assert user.blocked_until is not None
    assert datetime.now(UTC) < user.blocked_until <= (
        datetime.now(UTC) + timedelta(minutes=10, seconds=2)
    )
    assert session.scalar(
        select(AuditRecord).where(
            AuditRecord.target_ref == str(user.id),
            AuditRecord.action == "USER_BLOCKED",
            AuditRecord.reason == "Velocity limit exceeded",
        )
    ) is not None


def test_public_wallet_interface_names_are_available(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user = make_user("CUSTOMER")
    wallet = make_wallet(user)
    session.add_all(
        [
            Customer(user_id=user.id, verification_level="BASIC"),
            LimitPolicy(
                verification_level="BASIC",
                min_single_payment=Decimal("5.00"),
                max_single_payment=Decimal("10000.00"),
                daily_limit=Decimal("5000.00"),
            ),
        ]
    )
    service = WalletService(session)
    service.credit(wallet.id, Decimal("100.00"), "TOPUP", "Initial balance")
    session.commit()

    assert service.get_balances(wallet.id).available == Decimal("100.00")
    service.check_limits(wallet.id, Decimal("10.00"))
    with pytest.raises(LimitExceeded):
        service.check_limits(wallet.id, Decimal("10000.01"))

    payment_id = uuid4()
    service.hold(wallet.id, Decimal("10.00"), payment_id)
    session.commit()
    service.capture(payment_id)
    session.commit()
    assert service.get_balances(wallet.id).held == Decimal("0.00")


def test_block_and_unblock_require_support_or_admin(
    session: Session,
    make_user,
) -> None:
    customer = make_user("CUSTOMER")
    target = make_user("CUSTOMER")
    service = WalletService(session)

    with pytest.raises(PermissionDenied, match="SUPPORT or ADMIN"):
        service.block(target.id, "Review", customer.id)

    support = make_user("EMPLOYEE")
    session.add(Employee(user_id=support.id, role="SUPPORT"))
    session.commit()
    service.block(target.id, "Review", support.id)
    service.unblock(target.id, support.id, "Review complete")
    session.commit()

    record = session.scalar(
        select(AuditRecord).where(
            AuditRecord.target_ref == str(target.id),
            AuditRecord.action == "USER_UNBLOCKED",
        )
    )
    assert record is not None
    assert record.reason == "Review complete"


def test_credit_with_payment_id_returns_existing_entry(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user = make_user("CUSTOMER")
    wallet = make_wallet(user)
    service = WalletService(session)
    payment_id = uuid4()

    original = service.credit(
        wallet.id,
        Decimal("15.00"),
        "REFUND",
        "Payment refund",
        payment_id,
    )
    session.commit()
    retry = service.credit(
        wallet.id,
        Decimal("25.00"),
        "REFUND",
        "Repeated refund",
        payment_id,
    )
    session.commit()

    assert retry.id == original.id
    assert service.get_balance(wallet.id).available == Decimal("15.00")


def test_company_fee_wallet_id_is_available_to_other_modules(
    session: Session,
) -> None:
    company = User(
        name="PayLink Fee Income",
        phone="PAYLINK-FEE-INCOME",
        user_type="COMPANY",
        status="ACTIVE",
    )
    session.add(company)
    session.flush()
    wallet = Wallet(user_id=company.id, currency="EGP")
    session.add(wallet)
    session.commit()

    from app.accounts_wallet.service import get_company_wallet_id

    assert get_company_wallet_id(session) == wallet.id


def test_repeated_hold_is_returned_even_when_user_is_now_blocked(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user = make_user("CUSTOMER")
    wallet = make_wallet(user)
    service = WalletService(session)
    service.credit(wallet.id, Decimal("20.00"), "TOPUP", "Initial balance")
    payment_id = uuid4()
    original = service.hold_funds(wallet.id, Decimal("10.00"), payment_id)
    session.commit()

    user.status = "BLOCKED"
    user.blocked_until = datetime.now(UTC) + timedelta(minutes=10)
    session.commit()

    replay = service.hold_funds(wallet.id, Decimal("10.00"), payment_id)
    assert replay.id == original.id


def test_expired_temporary_block_is_audited_as_automatic_unblock(
    session: Session,
    make_user,
    make_wallet,
) -> None:
    user = make_user("CUSTOMER")
    wallet = make_wallet(user)
    service = WalletService(session)
    service.credit(wallet.id, Decimal("10.00"), "TOPUP", "Initial balance")
    system_user = User(
        name="PayLink Fee Income",
        phone="PAYLINK-FEE-INCOME",
        user_type="COMPANY",
        status="ACTIVE",
    )
    session.add(system_user)
    user.status = "BLOCKED"
    user.blocked_until = datetime.now(UTC) - timedelta(seconds=1)
    session.commit()

    service.hold_funds(wallet.id, Decimal("5.00"), uuid4())
    session.commit()
    assert not service.is_blocked(user.id)
    session.refresh(user)
    record = session.scalar(
        select(AuditRecord).where(
            AuditRecord.target_ref == str(user.id),
            AuditRecord.action == "USER_AUTO_UNBLOCKED",
        )
    )
    assert user.status == "ACTIVE"
    assert record is not None
    assert record.actor_id == system_user.id
    assert record.reason == "Temporary block expired"


