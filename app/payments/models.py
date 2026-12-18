"""Tables owned by Payment Processing."""
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

from .states import STATES, PaymentState, State


def utc_now() -> datetime:
    return datetime.now(UTC)


class Payment(Base):
    """One bill payment. It asks its current state object if a move is allowed."""

    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(String(40), unique=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)  # paid at an agent's shop
    biller_code: Mapped[str] = mapped_column(String(50))
    account_ref: Mapped[str] = mapped_column(String(100))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    fee: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    state: Mapped[str] = mapped_column(String(15), index=True)
    state_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    retry_count: Mapped[int] = mapped_column(default=0)
    next_requery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    history: Mapped[list["StateChange"]] = relationship(
        order_by="StateChange.id", lazy="selectin"
    )

    @classmethod
    def start(cls, **details) -> "Payment":
        payment = cls(**details)
        payment._move(PaymentState.INITIATED, "Payment created")
        return payment

    @property
    def _current(self) -> State:
        return STATES[self.state]

    @property
    def is_final(self) -> bool:
        return self._current.is_final

    def hold_funds(self, reason: str) -> None:
        self._move(self._current.hold_funds(), reason)

    def reject(self, reason: str) -> None:
        self._move(self._current.reject(), reason)

    def send_to_biller(self, reason: str) -> None:
        self._move(self._current.send_to_biller(), reason)

    def complete(self, reason: str) -> None:
        self._move(self._current.complete(), reason)

    def fail(self, reason: str) -> None:
        self._move(self._current.fail(), reason)

    def mark_unknown(self, reason: str) -> None:
        self._move(self._current.mark_unknown(), reason)

    def refund(self, reason: str) -> None:
        self._move(self._current.refund(), reason)

    def _move(self, new_state: PaymentState, reason: str) -> None:
        """The only place that changes the state, so every change is recorded."""
        change = StateChange(
            from_state=self.state, to_state=new_state, reason=reason[:255], changed_at=utc_now()
        )
        self.history.append(change)
        self.state = new_state
        self.state_changed_at = change.changed_at


class StateChange(Base):
    """One row per move: the payment's full, trustworthy history (FR-11, FR-20)."""

    __tablename__ = "state_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id"), index=True)
    from_state: Mapped[str | None] = mapped_column(String(15))
    to_state: Mapped[str] = mapped_column(String(15))
    reason: Mapped[str] = mapped_column(String(255))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RefundRequest(Base):
    """A customer asks for a completed payment back; support decides (FR-27)."""

    __tablename__ = "refund_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id"), unique=True)
    reason: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(10))  # PENDING, APPROVED or REJECTED
    decision_reason: Mapped[str | None] = mapped_column(String(255))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
