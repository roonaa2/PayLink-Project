"""The only file that connects Payment Processing to the other modules' real code."""
import logging
import os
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

from app.biller_catalog.models import Biller
from app.biller_integration.models import PaymentStatus
from app.database import engine
from app.fees import load_config, quote_fee
from app.fees.router import CONFIG_PATH
from app.notifications import PaymentEvent
from app.notifications.broker import QUEUE, publish_event

from .commands import run_due_commands
from .config import PaymentSettings
from .errors import PaymentNotFound
from .ports import BillerInfo, Modules
from .refunds import RefundService
from .service import Outcome, PaymentService
from .stand_ins import StandInAccounts, StandInWallet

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


class RabbitPublisher:
    """Publishes events from its own thread, so a payment never waits for the broker."""

    def __init__(self, url: str):
        self.url = url
        self.thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="events")
        self.channel = None

    def __call__(self, event: PaymentEvent) -> None:
        self.thread.submit(self._publish, event)

    def _publish(self, event: PaymentEvent) -> None:
        for attempt in (1, 2):  # The broker closes idle connections, so try a fresh one once.
            try:
                if self.channel is None:
                    channel = pika.BlockingConnection(pika.URLParameters(self.url)).channel()
                    channel.queue_declare(queue=QUEUE, durable=True)
                    self.channel = channel
                publish_event(self.channel, event)
                return
            except (pika.exceptions.AMQPError, OSError) as problem:
                self.channel = None
                log.warning("event %s, attempt %s: %r", event.payment_id, attempt, problem)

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


@asynccontextmanager
async def payments_running(app: FastAPI) -> AsyncIterator[None]:
    """Build the services, accept biller callbacks and run the background job."""
    log.warning("the wallet is a stand-in: balances are pretend until Accounts is connected")
    wallet, accounts = StandInWallet(), StandInAccounts()

    def connect(db: Session) -> Modules:
        return Modules(wallet, accounts, DatabaseCatalog(db), ConfiguredFees())

    settings = PaymentSettings()
    sessions = sessionmaker(engine, expire_on_commit=False)
    publisher = RabbitPublisher(os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/"))
    service = PaymentService(sessions, connect, app.state.biller_factory, publisher, settings)
    app.state.payment_service = service
    app.state.refund_service = RefundService(sessions, connect, publisher)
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
