from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.accounts_wallet.exceptions import InsufficientFunds
from app.accounts_wallet.models import User, Wallet
from app.accounts_wallet.service import WalletService

type HoldResult = tuple[str, Decimal]


def _run_concurrent_holds(
    test_engine,
    wallet_id: UUID,
    amount: Decimal,
    payment_ids: list[UUID],
) -> list[HoldResult]:
    barrier = Barrier(len(payment_ids))

    def attempt_hold(payment_id: UUID) -> HoldResult:
        with Session(test_engine, expire_on_commit=False) as thread_session:
            service = WalletService(thread_session)
            barrier.wait(timeout=30)
            try:
                service.hold_funds(wallet_id, amount, payment_id)
            except InsufficientFunds:
                available = service.get_balance(wallet_id).available
                thread_session.rollback()
                return "insufficient", available

            available = service.get_balance(wallet_id).available
            thread_session.commit()
            return "success", available

    with ThreadPoolExecutor(max_workers=len(payment_ids)) as executor:
        futures = [
            executor.submit(attempt_hold, payment_id)
            for payment_id in payment_ids
        ]
        return [future.result(timeout=60) for future in futures]


def _fund_wallet(
    session: Session,
    make_user,
    make_wallet,
    amount: Decimal,
) -> Wallet:
    user: User = make_user("CUSTOMER")
    wallet = make_wallet(user)
    WalletService(session).credit(
        wallet.id,
        amount,
        "TOPUP",
        "Concurrency test funding",
    )
    session.commit()
    return wallet


def test_two_concurrent_holds_cannot_overspend(
    session: Session,
    test_engine,
    make_user,
    make_wallet,
) -> None:
    wallet = _fund_wallet(
        session,
        make_user,
        make_wallet,
        Decimal("400.00"),
    )

    results = _run_concurrent_holds(
        test_engine,
        wallet.id,
        Decimal("352.50"),
        [uuid4(), uuid4()],
    )

    assert Counter(status for status, _ in results) == {
        "success": 1,
        "insufficient": 1,
    }
    assert all(available >= Decimal("0.00") for _, available in results)

    balance = WalletService(session).get_balance(wallet.id)
    assert balance.available == Decimal("47.50")
    assert balance.held == Decimal("352.50")


def test_stress_concurrent_holds_never_make_balance_negative(
    session: Session,
    test_engine,
    make_user,
    make_wallet,
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        "app.accounts_wallet.service.VELOCITY_PAYMENT_THRESHOLD",
        100,
    )
    wallet = _fund_wallet(
        session,
        make_user,
        make_wallet,
        Decimal("1000.00"),
    )

    results = _run_concurrent_holds(
        test_engine,
        wallet.id,
        Decimal("100.00"),
        [uuid4() for _ in range(50)],
    )

    assert Counter(status for status, _ in results) == {
        "success": 10,
        "insufficient": 40,
    }
    assert all(available >= Decimal("0.00") for _, available in results)

    balance = WalletService(session).get_balance(wallet.id)
    assert balance.available == Decimal("0.00")
    assert balance.held == Decimal("1000.00")
