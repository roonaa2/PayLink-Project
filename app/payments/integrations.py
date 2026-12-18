"""The only file that connects Payment Processing to the other modules' real code."""
import logging
import os
import time
import uuid
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal

import pika
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.accounts_wallet import exceptions as wallet_errors
from app.accounts_wallet.models import Agent, User, Wallet
from app.accounts_wallet.service import WalletService, get_company_wallet_id
from app.biller_catalog.models import Biller
from app.biller_integration.factory import BillerFactory
from app.biller_integration.models import PaymentStatus
from app.database import engine
from app.fees import commission, load_config, quote_fee
from app.fees.router import CONFIG_PATH
from app.notifications import PaymentEvent
from app.notifications.broker import QUEUE, publish_event

from .commands import run_due_commands
from .config import PaymentSettings
from .errors import PaymentNotFound
from .ports import BillerInfo, HoldRefused, InsufficientFunds, Modules
from .refunds import RefundService
from .service import Outcome, PaymentService

log = logging.getLogger("payments")


class DatabaseCatalog:
    def __init__(self, db: Session):
        self.db = db

    def find_active(self, biller_code: str) -> BillerInfo | None:
        same_code = func.upper(Biller.code) == biller_code.strip().upper()
        biller = self.db.scalar(select(Biller).where(same_code, Biller.is_active))
        if biller is None:
            return None
        return BillerInfo(biller.code, biller.category, biller.min_amount, biller.max_amount)


class ConfiguredFees:
    def fee_for(self, biller: BillerInfo, amount: Decimal) -> Decimal:
        today = datetime.now(UTC).date()
        return quote_fee(load_config(CONFIG_PATH), biller.code, biller.category, amount, today)

    def commission_on(self, fee: Decimal) -> Decimal:
        return commission(load_config(CONFIG_PATH), fee)


class LedgerWallet:
    """Arwa's WalletService, behind our Wallet port.

    Her service works with wallet ids and her own errors; we work with customer ids and
    HoldRefused. This class translates, and nothing else. It never commits: the payment
    service commits the payment and the ledger entries together.
    """

    def __init__(self, db: Session):
        self.db = db
        self.wallets = WalletService(db)

    def hold_funds(self, customer_id: uuid.UUID, amount: Decimal, payment_id: uuid.UUID) -> None:
        wallet_id = self._wallet_of(customer_id)
        try:
            self.wallets.hold_funds(wallet_id, amount, payment_id)
        except wallet_errors.InsufficientFunds as problem:
            raise InsufficientFunds() from problem
        except (wallet_errors.LimitExceeded, wallet_errors.AccountBlocked) as problem:
            # Her velocity rule blocks the account in this same transaction. Our caller
            # commits the REJECTED payment, so the block is saved with it.
            raise HoldRefused(str(problem)) from problem

    def capture_hold(self, payment_id: uuid.UUID) -> None:
        self.wallets.capture_hold(payment_id)

    def release_hold(self, payment_id: uuid.UUID) -> None:
        self.wallets.release_hold(payment_id)

    def refund(self, customer_id: uuid.UUID, amount: Decimal, payment_id: uuid.UUID) -> None:
        # Not her refund(), which gives back amount + fee: we give back the bill amount only
        # (see docs/contributions/asmaa-farouq.md). Passing payment_id makes a repeat harmless.
        wallet_id = self._wallet_of(customer_id)
        description = f"Refund for payment {payment_id}"
        self.wallets.credit(wallet_id, amount, "REFUND", description, payment_id)

    def share_fee(
        self,
        payment_id: uuid.UUID,
        agent_id: uuid.UUID | None,
        agent_share: Decimal,
        paylink_share: Decimal,
    ) -> None:
        # credit() with a payment_id returns the existing entry on a repeat, so never twice.
        if agent_id is not None and agent_share > 0:
            agent_wallet = self._wallet_of(agent_id)
            reason = f"Commission on payment {payment_id}"
            self.wallets.credit(agent_wallet, agent_share, "COMMISSION", reason, payment_id)
        if paylink_share > 0:
            company_wallet = get_company_wallet_id(self.db)
            reason = f"Fee income from payment {payment_id}"
            self.wallets.credit(company_wallet, paylink_share, "FEE", reason, payment_id)

    def _wallet_of(self, customer_id: uuid.UUID) -> uuid.UUID:
        wallet_id = self.db.scalar(select(Wallet.id).where(Wallet.user_id == customer_id))
        if wallet_id is None:
            raise HoldRefused("No wallet for this customer")
        return wallet_id


class DatabaseAccounts:
    """Customer details from the Accounts tables."""

    def __init__(self, db: Session):
        self.db = db

    def refusal_reason(self, customer_id: uuid.UUID, amount: Decimal) -> str | None:
        # Blocking, velocity and limits are checked by WalletService.hold_funds, under the
        # wallet's row lock. Checking them here as well would only repeat the same queries.
        return None

    def phone_of(self, customer_id: uuid.UUID) -> str:
        return self.db.scalar(select(User.phone).where(User.id == customer_id)) or ""

    def is_agent(self, agent_id: uuid.UUID) -> bool:
        return self.db.get(Agent, agent_id) is not None


def connect_modules(db: Session) -> Modules:
    """The real modules, all using the payment's own database session."""
    return Modules(LedgerWallet(db), DatabaseAccounts(db), DatabaseCatalog(db), ConfiguredFees())


class RabbitPublisher:
    """Publishes events from its own thread, so a payment never waits for the broker."""

    WAITS = (1, 3, 10, 30, 60)  # seconds between tries: about 100 s, a slow RabbitMQ restart

    def __init__(self, url: str, sleep=time.sleep):
        self.url = url
        self.sleep = sleep
        self.thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="events")
        self.channel = None

    def __call__(self, event: PaymentEvent) -> None:
        self.thread.submit(self._publish, event)

    def _publish(self, event: PaymentEvent) -> None:
        for attempt, wait in enumerate((*self.WAITS, None), start=1):
            try:
                if self.channel is None:  # The broker closes idle connections: open a fresh one.
                    channel = pika.BlockingConnection(pika.URLParameters(self.url)).channel()
                    channel.queue_declare(queue=QUEUE, durable=True)
                    self.channel = channel
                publish_event(self.channel, event)
                return
            except (pika.exceptions.AMQPError, OSError) as problem:
                self.channel = None
                log.warning("event %s, attempt %s: %r", event.payment_id, attempt, problem)
                if wait is not None:
                    self.sleep(wait)
        log.error("event %s lost: the broker did not answer", event.payment_id)

    def close(self) -> None:
        self.thread.shutdown(wait=True)


def callback_handler(service: PaymentService):
    """What the Biller Integration callback endpoint calls for each new callback."""

    async def handle(*, payment_reference: str, status: str, provider_event_id: str) -> None:
        result = PaymentStatus.COMPLETED if status == "success" else PaymentStatus.FAILED
        outcome = Outcome(result, f"Biller callback {provider_event_id}: {status}")
        try:
            await run_in_threadpool(service.apply_outcome, payment_reference, outcome)
        except PaymentNotFound:
            log.warning("callback for an unknown payment: %s", payment_reference)

    return handle


def worker_payment_service(sessions: sessionmaker, notify) -> PaymentService:
    """For the reconciliation worker: it settles payments, but never calls a biller."""
    return PaymentService(sessions, connect_modules, BillerFactory({}), notify, PaymentSettings())


@asynccontextmanager
async def payments_running(app: FastAPI) -> AsyncIterator[None]:
    """Build the services, accept biller callbacks and run the background job."""
    settings = PaymentSettings()
    sessions = sessionmaker(engine, expire_on_commit=False)
    publisher = RabbitPublisher(os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/"))
    service = PaymentService(sessions, connect_modules, app.state.biller_factory, publisher, settings)
    app.state.payment_service = service
    app.state.refund_service = RefundService(sessions, connect_modules, publisher)
    app.state.biller_callback_handler = callback_handler(service)

    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        run_due_commands,
        "interval",
        args=[service],
        seconds=settings.payment_check_every_seconds,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)
        publisher.close()
