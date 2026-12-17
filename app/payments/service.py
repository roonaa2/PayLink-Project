"""Payment Processing use cases: the steps of paying a bill, in the right order."""
import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from decimal import Decimal

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.biller_integration.errors import BillerError, BillerRejected
from app.biller_integration.factory import BillerFactory
from app.biller_integration.models import PaymentResult, PaymentStatus
from app.notifications import PaymentEvent

from .models import Payment
from .ports import ConnectModules, InsufficientFunds
from .states import PaymentState

log = logging.getLogger("payments")


class BillerNotFound(Exception):
    """The biller is not in the catalog, is disabled, or has no integration."""


class IdempotencyConflict(Exception):
    """The idempotency key was already used for a different request."""


class PaymentNotFound(Exception):
    """No payment has this reference."""


@dataclass(frozen=True)
class PaymentRequest:
    customer_id: uuid.UUID
    biller_code: str
    account_ref: str
    amount: Decimal
    idempotency_key: str

    def is_same_as(self, payment: Payment) -> bool:
        return (
            payment.customer_id == self.customer_id
            and payment.biller_code == self.biller_code
            and payment.account_ref == self.account_ref
            and payment.amount == self.amount
        )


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
        notify: Callable[[PaymentEvent], None],
        biller_timeout_seconds: float,
    ):
        self.sessions = sessions
        self.connect = connect
        self.billers = billers
        self.notify = notify
        self.biller_timeout_seconds = biller_timeout_seconds

    async def pay(self, request: PaymentRequest) -> Payment:
        """Hold the money, ask the biller, then capture or release.

        The database work is in two short transactions with the biller call between them,
        so a slow biller never keeps a database connection or a row lock busy.
        """
        adapter = self._adapter(request.biller_code)
        payment, is_new = await run_in_threadpool(self._accept_once, request)
        if not is_new or payment.state != PaymentState.SENT_TO_BILLER:
            return payment
        outcome = await self._ask(
            adapter.pay(payment.account_ref, payment.amount, payment.reference)
        )
        return await run_in_threadpool(self.apply_outcome, payment.reference, outcome)

    def apply_outcome(self, reference: str, outcome: Outcome) -> Payment:
        """Move the payment and its money together, in one transaction."""
        with self.sessions.begin() as db:
            payment = self._find(db, reference, lock=True)
            if outcome.status == PaymentStatus.ACCEPTED:
                return payment  # The biller will call us back later.
            if payment.is_final:
                log.warning("late %s ignored: %s is %s", outcome.status, reference, payment.state)
                return payment
            modules = self.connect(db)
            if outcome.status == PaymentStatus.COMPLETED:
                payment.complete(outcome.message)
                modules.wallet.capture_hold(payment.id)
            elif outcome.status == PaymentStatus.FAILED:
                payment.fail(outcome.message)
                modules.wallet.release_hold(payment.id)
                payment.refund("Held money returned to the wallet")
            elif payment.state == PaymentState.SENT_TO_BILLER:
                payment.mark_unknown(outcome.message)  # The money stays held.
            phone = modules.accounts.phone_of(payment.customer_id)
        self._tell_customer(payment, phone, outcome)
        return payment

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
            else:
                reason = modules.accounts.refusal_reason(request.customer_id, request.amount)
            if reason:
                payment.reject(reason)
                return payment
            try:
                modules.wallet.hold_funds(request.customer_id, payment.total, payment.id)
            except InsufficientFunds:
                payment.reject("Insufficient funds")
                return payment
            payment.hold_funds(f"{payment.total} EGP held")
            payment.send_to_biller(f"Sent to {payment.biller_code}")
            return payment

    async def _ask(self, call: Awaitable[PaymentResult]) -> Outcome:
        """Only a clear refusal is FAILED. Silence or an error means we do not know."""
        try:
            async with asyncio.timeout(self.biller_timeout_seconds):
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
        event = PaymentEvent(payment.reference, phone, status, str(payment.total))
        try:
            self.notify(event)
        except Exception:  # A broken broker must never break a finished payment.
            log.exception("could not publish the event for %s", payment.reference)

    def _adapter(self, biller_code: str):
        try:
            return self.billers.get(biller_code)
        except ValueError as error:
            raise BillerNotFound(biller_code) from error

    def _find(self, db: Session, reference: str, lock: bool = False) -> Payment:
        query = select(Payment).where(Payment.reference == reference)
        payment = db.scalar(query.with_for_update() if lock else query)
        if payment is None:
            raise PaymentNotFound(reference)
        return payment
