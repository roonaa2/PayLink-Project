"""Payment Processing use cases: the steps of paying a bill, in the right order."""
import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.biller_integration.errors import BillerError, BillerRejected
from app.biller_integration.factory import BillerFactory
from app.biller_integration.models import PaymentResult, PaymentStatus

from .config import PaymentSettings
from .errors import (
    AmountNeeded,
    BillerNotAnswering,
    BillerNotFound,
    BillNotFound,
    IdempotencyConflict,
    PaymentNotFound,
)
from .events import Notify, tell_customer
from .models import Payment, utc_now
from .ports import ConnectModules, HoldRefused
from .states import PaymentState

log = logging.getLogger("payments")


@dataclass(frozen=True)
class PaymentRequest:
    customer_id: uuid.UUID
    biller_code: str
    account_ref: str
    amount: Decimal
    idempotency_key: str
    agent_id: uuid.UUID | None = None  # set when the customer pays at an agent's shop

    def is_same_as(self, payment: Payment) -> bool:
        return (
            payment.customer_id == self.customer_id
            and payment.agent_id == self.agent_id
            and payment.biller_code.upper() == self.biller_code.upper()
            and payment.account_ref == self.account_ref
            and payment.amount == self.amount
        )


@dataclass(frozen=True)
class Quote:
    biller_code: str
    account_ref: str
    amount: Decimal
    fee: Decimal
    total: Decimal


@dataclass(frozen=True)
class PaymentRecord:
    """What reconciliation needs to know about one payment."""

    reference: str
    biller_code: str
    amount: Decimal
    fee: Decimal
    state: str


@dataclass(frozen=True)
class Outcome:
    """What we learned from the biller."""

    status: PaymentStatus
    message: str


class PaymentService:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        connect: ConnectModules,
        billers: BillerFactory,
        notify: Notify,
        settings: PaymentSettings,
        clock: Callable[[], datetime] = utc_now,
    ):
        self.sessions = sessions
        self.connect = connect
        self.billers = billers
        self.notify = notify
        self.settings = settings
        self.clock = clock

    async def inquire(
        self, biller_code: str, account_ref: str, amount: Decimal | None = None
    ) -> Quote:
        """Amount, fee and total before paying. Nothing is saved."""
        adapter = self._adapter(biller_code)
        try:
            async with asyncio.timeout(self.settings.biller_timeout_seconds):
                bill = await adapter.inquire(account_ref)
        except BillerRejected as refusal:
            raise BillNotFound(str(refusal)) from refusal
        except (TimeoutError, BillerError) as problem:
            raise BillerNotAnswering(biller_code) from problem
        amount = bill.amount or amount  # A prepaid top-up has no bill: the customer chooses.
        if not amount:
            raise AmountNeeded(biller_code)
        return await run_in_threadpool(self._quote, biller_code, account_ref, amount)

    def _quote(self, biller_code: str, account_ref: str, amount: Decimal) -> Quote:
        with self.sessions() as db:
            modules = self.connect(db)
            biller = modules.catalog.find_active(biller_code)
            if biller is None:
                raise BillerNotFound(biller_code)
            fee = modules.fees.fee_for(biller, amount)
        return Quote(biller.code, account_ref, amount, fee, amount + fee)

    async def pay(self, request: PaymentRequest) -> Payment:
        """Hold the money, ask the biller, then capture or release.

        The database work is in two short transactions with the biller call between them,
        so a slow biller never keeps a database connection or a row lock busy.
        """
        adapter = self._adapter(request.biller_code)
        payment, is_new = await run_in_threadpool(self._accept, request)
        if not is_new or payment.state != PaymentState.SENT_TO_BILLER:
            return payment
        outcome = await self._ask(
            adapter.pay(payment.account_ref, payment.amount, payment.reference)
        )
        return await run_in_threadpool(self.apply_outcome, payment.reference, outcome)

    def get(self, reference: str) -> Payment:
        with self.sessions() as db:
            return self._find(db, reference)

    def search(
        self,
        reference: str | None,
        customer_id: uuid.UUID | None,
        state: PaymentState | None,
        limit: int,
    ) -> list[Payment]:
        query = select(Payment).order_by(Payment.created_at.desc()).limit(limit)
        if reference:
            query = query.where(Payment.reference.startswith(reference.upper(), autoescape=True))
        if customer_id:
            query = query.where(Payment.customer_id == customer_id)
        if state:
            query = query.where(Payment.state == state)
        with self.sessions() as db:
            return list(db.scalars(query))

    async def requery(self, reference: str) -> Payment:
        """Ask the biller what happened to an Unknown payment.

        Unlike pay(), an error here never means FAILED: refusing our question is not the
        same as refusing the payment, and a wrong guess would refund a paid bill.
        """
        payment = await run_in_threadpool(self._claim_requery, reference)
        if payment is None:
            return await run_in_threadpool(self.get, reference)
        try:
            async with asyncio.timeout(self.settings.biller_timeout_seconds):
                adapter = self._adapter(payment.biller_code)
                result = await adapter.query_payment_status(reference)
            outcome = Outcome(result.status, result.message)
        except Exception as problem:
            log.warning("re-query of %s failed", reference, exc_info=True)
            outcome = Outcome(PaymentStatus.UNKNOWN, str(problem))
        return await run_in_threadpool(self.apply_outcome, reference, outcome)

    def due_for_requery(self) -> list[str]:
        return self._references(*self._requery_is_due())

    def _requery_is_due(self):
        return Payment.state == PaymentState.UNKNOWN, Payment.next_requery_at <= self.clock()

    def _claim_requery(self, reference: str) -> Payment | None:
        """Let only one server process ask. If it crashes, the payment is due again later."""
        with self.sessions.begin() as db:
            query = select(Payment).where(Payment.reference == reference, *self._requery_is_due())
            payment = db.scalar(query.with_for_update())
            if payment is not None:
                lease = timedelta(seconds=2 * self.settings.biller_timeout_seconds)
                payment.next_requery_at = self.clock() + lease
            return payment

    def waiting_too_long(self) -> list[str]:
        limit = self.clock() - timedelta(seconds=self.settings.payment_callback_wait_seconds)
        return self._references(
            Payment.state == PaymentState.SENT_TO_BILLER, Payment.state_changed_at <= limit
        )

    def apply_outcome(self, reference: str, outcome: Outcome) -> Payment:
        """Move the payment and its money together, in one transaction."""
        with self.sessions.begin() as db:
            payment = self._find(db, reference, lock=True)
            accepted = outcome.status == PaymentStatus.ACCEPTED
            if accepted and payment.state != PaymentState.UNKNOWN:
                return payment  # The biller will call us back later.
            if payment.is_final:
                log.warning("late %s ignored: %s is %s", outcome.status, reference, payment.state)
                return payment
            modules = self.connect(db)
            if outcome.status == PaymentStatus.COMPLETED:
                payment.complete(outcome.message)
                modules.wallet.capture_hold(payment.id)
                self._share_fee(payment, modules)
            elif outcome.status == PaymentStatus.FAILED:
                payment.fail(outcome.message)
                modules.wallet.release_hold(payment.id)
                payment.refund("Held money returned to the wallet")
            else:
                self._still_unclear(payment, outcome)  # The money stays held.
            phone = modules.accounts.phone_of(payment.customer_id)
        self._tell_customer(payment, phone, outcome)
        return payment

    def records_for_day(self, day: date, biller_code: str | None = None) -> list[PaymentRecord]:
        """Payments created on this day (UTC), oldest first. Rejected ones never left PayLink."""
        start = datetime.combine(day, time.min, tzinfo=UTC)
        conditions = [
            Payment.created_at >= start,
            Payment.created_at < start + timedelta(days=1),
            Payment.state != PaymentState.REJECTED,
        ]
        if biller_code:
            conditions.append(func.upper(Payment.biller_code) == biller_code.upper())
        with self.sessions() as db:
            payments = db.scalars(select(Payment).where(*conditions).order_by(Payment.created_at))
            return [
                PaymentRecord(p.reference, p.biller_code, p.amount, p.fee, p.state) for p in payments
            ]

    def settle_unknown(self, reference: str, paid: bool, reason: str) -> Payment:
        """Reconciliation's answer for an Unknown payment: the biller's own file decides.

        Only an Unknown payment changes. A repeat (the same file twice) changes nothing.
        """
        status = PaymentStatus.COMPLETED if paid else PaymentStatus.FAILED
        payment = self.get(reference)
        if payment.state != PaymentState.UNKNOWN:
            return payment
        return self.apply_outcome(reference, Outcome(status, reason))

    def _share_fee(self, payment: Payment, modules) -> None:
        """The agent's commission and PayLink's income, in the same transaction as the capture."""
        agent_share = modules.fees.commission_on(payment.fee) if payment.agent_id else Decimal("0.00")
        modules.wallet.share_fee(payment.id, payment.agent_id, agent_share, payment.fee - agent_share)

    def _still_unclear(self, payment: Payment, outcome: Outcome) -> None:
        """Plan the next question, or stop asking and leave it to reconciliation."""
        if payment.state == PaymentState.SENT_TO_BILLER:
            payment.mark_unknown(outcome.message)
        else:
            payment.retry_count += 1
        times = (0, *self.settings.payment_requery_seconds)
        tries = payment.retry_count
        if tries + 1 < len(times):
            wait = timedelta(seconds=times[tries + 1] - times[tries])
            payment.next_requery_at = self.clock() + wait
        else:
            payment.next_requery_at = None

    def _accept(self, request: PaymentRequest) -> tuple[Payment, bool]:
        """Return the payment for this request, and True if this call created it.

        Two identical requests can both find nothing and both try to create. The UNIQUE
        idempotency_key lets only one succeed; the other returns the winner's payment.
        """
        existing = self._original(request)
        if existing is not None:
            return existing, False
        try:
            return self._create(request), True
        except IntegrityError:
            existing = self._original(request)
            if existing is None:
                raise  # Some other database error, not a repeated key.
            return existing, False

    def _original(self, request: PaymentRequest) -> Payment | None:
        with self.sessions() as db:
            payment = db.scalar(
                select(Payment).where(Payment.idempotency_key == request.idempotency_key)
            )
        if payment is not None and not request.is_same_as(payment):
            raise IdempotencyConflict(request.idempotency_key)
        return payment

    def _create(self, request: PaymentRequest) -> Payment:
        """Check, hold the money and record SENT_TO_BILLER, before the biller is called."""
        with self.sessions.begin() as db:
            modules = self.connect(db)
            biller = modules.catalog.find_active(request.biller_code)
            if biller is None:
                raise BillerNotFound(request.biller_code)
            fee = modules.fees.fee_for(biller, request.amount)
            payment = Payment.start(
                id=uuid.uuid4(),
                reference=f"PL-{uuid.uuid4().hex[:12].upper()}",
                idempotency_key=request.idempotency_key,
                customer_id=request.customer_id,
                agent_id=request.agent_id,
                biller_code=biller.code,
                account_ref=request.account_ref,
                amount=request.amount,
                fee=fee,
                total=request.amount + fee,
            )
            db.add(payment)
            db.flush()

            if not biller.min_amount <= request.amount <= biller.max_amount:
                reason = f"Amount must be {biller.min_amount} to {biller.max_amount} EGP"
            elif request.agent_id and not modules.accounts.is_agent(request.agent_id):
                reason = "Unknown agent"
            else:
                reason = modules.accounts.refusal_reason(request.customer_id, request.amount)
            if reason:
                payment.reject(reason)
                return payment
            try:
                modules.wallet.hold_funds(request.customer_id, payment.total, payment.id)
            except HoldRefused as refusal:
                # Returning (not raising) commits, so a velocity block made by the wallet stays.
                payment.reject(str(refusal))
                return payment
            payment.hold_funds(f"{payment.total} EGP held")
            payment.send_to_biller(f"Sent to {payment.biller_code}")
            return payment

    async def _ask(self, call: Awaitable[PaymentResult]) -> Outcome:
        """Only a clear refusal is FAILED. Silence or an error means we do not know."""
        try:
            async with asyncio.timeout(self.settings.biller_timeout_seconds):
                result = await call
        except BillerRejected as refusal:
            return Outcome(PaymentStatus.FAILED, str(refusal))
        except (TimeoutError, BillerError) as problem:
            return Outcome(PaymentStatus.UNKNOWN, str(problem) or "No answer from the biller")
        return Outcome(result.status, result.message)

    def _tell_customer(self, payment: Payment, phone: str, outcome: Outcome) -> None:
        if payment.state == PaymentState.COMPLETED:
            status = "completed"
        elif payment.state == PaymentState.REFUNDED:
            status = f"failed, your money is back in your wallet. Reason: {outcome.message}"
        else:
            return
        tell_customer(self.notify, payment, phone, status)

    def _adapter(self, biller_code: str):
        try:
            return self.billers.get(biller_code)
        except ValueError as error:
            raise BillerNotFound(biller_code) from error

    def _references(self, *conditions) -> list[str]:
        with self.sessions() as db:
            query = select(Payment.reference).where(*conditions).order_by(Payment.created_at)
            return list(db.scalars(query))

    def _find(self, db: Session, reference: str, lock: bool = False) -> Payment:
        query = select(Payment).where(Payment.reference == reference)
        payment = db.scalar(query.with_for_update() if lock else query)
        if payment is None:
            raise PaymentNotFound(reference)
        return payment
