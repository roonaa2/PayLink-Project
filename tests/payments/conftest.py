"""Fakes for the other modules, so these tests check only Payment Processing.

RealWalletPayLink is the exception: it uses the real wallet, for test_real_wallet.py.
"""
import asyncio
import os
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.accounts_wallet.models import LedgerEntry, User, Wallet
from app.accounts_wallet.service import WalletService
from app.biller_integration.base import BillerAdapter
from app.biller_integration.factory import BillerFactory
from app.biller_integration.models import InquiryResult, PaymentResult, PaymentStatus
from app.payments.config import PaymentSettings
from app.payments.integrations import DatabaseAccounts, LedgerWallet
from app.payments.models import Payment, RefundRequest, StateChange, utc_now
from app.payments.ports import BillerInfo, InsufficientFunds, Modules
from app.payments.refunds import RefundService
from app.payments.service import PaymentRequest, PaymentService

TABLES = [Payment.__table__, StateChange.__table__, RefundRequest.__table__]


class FakeWallet:
    def __init__(self, available: str):
        self.available = Decimal(available)
        self.holds: dict[uuid.UUID, Decimal] = {}

    @property
    def held(self) -> Decimal:
        return sum(self.holds.values(), Decimal(0))

    def hold_funds(self, customer_id, amount, payment_id):
        if amount > self.available:
            raise InsufficientFunds
        self.available -= amount
        self.holds[payment_id] = amount

    def capture_hold(self, payment_id):
        del self.holds[payment_id]

    def release_hold(self, payment_id):
        self.available += self.holds.pop(payment_id)

    def refund(self, customer_id, amount, payment_id):
        self.available += amount


class FakeAccounts:
    refusal = None

    def refusal_reason(self, customer_id, amount):
        return self.refusal

    def phone_of(self, customer_id):
        return "01000000000"


class FakeCatalog:
    def find_active(self, biller_code):
        if biller_code != "ELECTROCO":
            return None
        return BillerInfo("ELECTROCO", "electricity", Decimal("5.00"), Decimal("10000.00"))


class FakeFees:
    def fee_for(self, biller, amount):
        return Decimal("2.50")


class FakeBiller(BillerAdapter):
    """Answers whatever the test tells it to, after an optional delay."""

    def __init__(self):
        self.delay = 0.0
        self.answers: list = [PaymentStatus.COMPLETED]
        self.payments: list[str] = []
        self.queries: list[str] = []

    async def _answer(self, reference):
        await asyncio.sleep(self.delay)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return PaymentResult("Fake", reference, answer, f"biller says {answer.value}")

    async def inquire(self, customer_reference):
        await asyncio.sleep(self.delay)
        if isinstance(self.answers[0], Exception):
            raise self.answers[0]
        return InquiryResult("Fake", customer_reference, Decimal("350.00"))

    async def pay(self, customer_reference, amount, payment_reference):
        self.payments.append(payment_reference)
        return await self._answer(payment_reference)

    async def query_payment_status(self, payment_reference):
        self.queries.append(payment_reference)
        return await self._answer(payment_reference)


class PayLink:
    """The service with all its fakes, in one place."""

    def __init__(self, sessions):
        self.sessions = sessions
        self.wallet = FakeWallet("1000.00")
        self.accounts = FakeAccounts()
        self.biller = FakeBiller()
        self.events = []

        def connect(db):
            return Modules(self.wallet, self.accounts, FakeCatalog(), FakeFees())

        self.service = PaymentService(
            sessions=sessions,
            connect=connect,
            billers=BillerFactory({"ELECTROCO": self.biller}),
            notify=self.events.append,
            settings=PaymentSettings(biller_timeout_seconds=0.10),
            clock=lambda: utc_now() + self.time_passed,
        )
        self.refunds = RefundService(sessions, connect, self.events.append)
        self.time_passed = timedelta(0)
        self.customer_id = uuid.uuid4()

    def wait(self, **time):
        """Move the clock forward, so a 15-minute wait takes no time in a test."""
        self.time_passed += timedelta(**time)

    def request(self, amount="350.00", key=None, **changes) -> PaymentRequest:
        details = {
            "customer_id": self.customer_id,
            "biller_code": "ELECTROCO",
            "account_ref": "METER-1",
            "amount": Decimal(amount),
            "idempotency_key": key or uuid.uuid4().hex,
        }
        return PaymentRequest(**details | changes)


@pytest.fixture
def sessions():
    """SQLite in memory by default. TEST_DATABASE_URL (or CI's PAYLINK_TEST_DATABASE_URL) means PostgreSQL."""
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("PAYLINK_TEST_DATABASE_URL")
    if url:
        engine = create_engine(url)
    else:
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
    metadata = Payment.metadata
    metadata.drop_all(engine, tables=TABLES)
    metadata.create_all(engine, tables=TABLES)
    yield sessionmaker(engine, expire_on_commit=False)
    metadata.drop_all(engine, tables=TABLES)
    engine.dispose()


@pytest.fixture
def paylink(sessions):
    return PayLink(sessions)


class RealWalletPayLink:
    """The service with Arwa's real wallet (PostgreSQL); biller, catalog and fees stay fake."""

    def __init__(self, engine, session):
        self.db = session
        self.biller = FakeBiller()
        self.events = []
        sessions = sessionmaker(engine, expire_on_commit=False)

        def connect(db):
            return Modules(LedgerWallet(db), DatabaseAccounts(db), FakeCatalog(), FakeFees())

        self.service = PaymentService(
            sessions=sessions,
            connect=connect,
            billers=BillerFactory({"ELECTROCO": self.biller}),
            notify=self.events.append,
            settings=PaymentSettings(biller_timeout_seconds=0.10),
        )
        self.refunds = RefundService(sessions, connect, self.events.append)

    def customer(self, balance="1000.00", phone=None) -> User:
        user = User(name="Test customer", phone=phone or uuid.uuid4().hex[:12], user_type="CUSTOMER")
        self.db.add(user)
        self.db.flush()
        wallet = Wallet(user_id=user.id)
        self.db.add(wallet)
        self.db.flush()
        WalletService(self.db).credit(wallet.id, Decimal(balance), "TOPUP", "test top-up")
        self.db.commit()
        return user

    def request(self, user, amount="350.00") -> PaymentRequest:
        return PaymentRequest(
            customer_id=user.id,
            biller_code="ELECTROCO",
            account_ref="METER-1",
            amount=Decimal(amount),
            idempotency_key=uuid.uuid4().hex,
        )

    def balance(self, user):
        self.db.expire_all()
        wallet_id = self.db.scalar(select(Wallet.id).where(Wallet.user_id == user.id))
        return WalletService(self.db).get_balance(wallet_id)

    def ledger(self, payment):
        self.db.expire_all()
        query = select(LedgerEntry.entry_type).where(LedgerEntry.payment_id == payment.id)
        return sorted(self.db.scalars(query))


@pytest.fixture
def real(test_engine, session):
    """Uses the shared PostgreSQL fixtures from tests/conftest.py, which clean every table."""
    return RealWalletPayLink(test_engine, session)
