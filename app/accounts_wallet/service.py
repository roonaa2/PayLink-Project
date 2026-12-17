from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounts_wallet.exceptions import (
    AccountBlocked,
    InsufficientFunds,
    InvalidOperation,
    LimitExceeded,
)
from app.accounts_wallet.models import (
    AuditRecord,
    Customer,
    LedgerEntry,
    LimitPolicy,
    User,
    Wallet,
)

_CREDIT_ENTRY_TYPES = frozenset({"TOPUP", "COMMISSION", "REFUND"})


@dataclass(frozen=True)
class WalletBalance:
    available: Decimal
    held: Decimal


class WalletService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_balance(self, wallet_id: UUID) -> WalletBalance:
        statement = select(
            func.coalesce(
                func.sum(LedgerEntry.available_delta),
                Decimal("0.00"),
            ),
            func.coalesce(
                func.sum(LedgerEntry.held_delta),
                Decimal("0.00"),
            ),
        ).where(LedgerEntry.wallet_id == wallet_id)
        available, held = self.session.execute(statement).one()
        return WalletBalance(available=available, held=held)

    def credit(
        self,
        wallet_id: UUID,
        amount: Decimal,
        entry_type: str,
        description: str,
        payment_id: UUID | None = None,
    ) -> LedgerEntry:
        if not isinstance(amount, Decimal):
            raise TypeError("amount must be a Decimal")
        if not amount.is_finite() or amount <= 0:
            raise ValueError("amount must be greater than zero")
        if entry_type not in _CREDIT_ENTRY_TYPES:
            raise ValueError("entry_type must be TOPUP, COMMISSION, or REFUND")

        entry = LedgerEntry(
            wallet_id=wallet_id,
            payment_id=payment_id,
            entry_type=entry_type,
            available_delta=amount,
            held_delta=Decimal("0.00"),
            description=description,
        )
        self.session.add(entry)
        self.session.flush()
        return entry

    def history(self, wallet_id: UUID) -> list[LedgerEntry]:
        statement = (
            select(LedgerEntry)
            .where(LedgerEntry.wallet_id == wallet_id)
            .order_by(LedgerEntry.created_at.desc(), LedgerEntry.id.desc())
        )
        return list(self.session.scalars(statement).all())

    def hold_funds(
        self,
        wallet_id: UUID,
        amount: Decimal,
        payment_id: UUID,
    ) -> LedgerEntry:
        if not isinstance(amount, Decimal):
            raise TypeError("amount must be a Decimal")
        if not amount.is_finite() or amount <= 0:
            raise ValueError("amount must be greater than zero")

        wallet = self._lock_wallet(wallet_id)
        user = self._lock_user(wallet.user_id)
        if self._is_user_blocked(user):
            raise AccountBlocked("User is blocked")

        existing_hold = self._find_payment_entry(
            payment_id,
            "HOLD",
            wallet_id=wallet_id,
        )
        if existing_hold is not None:
            return existing_hold

        if self._find_payment_entry(payment_id, "RELEASE", wallet_id) is not None:
            raise InvalidOperation("Cannot create a hold after it has been released")
        if self._find_payment_entry(payment_id, "CAPTURE", wallet_id) is not None:
            raise InvalidOperation("Cannot create a hold after it has been captured")

        policy = self._limit_policy_for_user(user.id)
        if policy is not None:
            if amount < policy.min_single_payment:
                raise LimitExceeded("minimum single-payment limit exceeded")
            if amount > policy.max_single_payment:
                raise LimitExceeded("maximum single-payment limit exceeded")
            daily_total = self._daily_holds(wallet_id)
            if daily_total + amount > policy.daily_limit:
                raise LimitExceeded("daily limit exceeded")

        if self.get_balance(wallet_id).available < amount:
            raise InsufficientFunds("Available balance is insufficient")

        return self._append_entry(
            wallet_id=wallet_id,
            payment_id=payment_id,
            entry_type="HOLD",
            available_delta=-amount,
            held_delta=amount,
            description=f"Funds held for payment {payment_id}",
        )

    def release_hold(self, payment_id: UUID) -> LedgerEntry:
        hold = self._lock_payment_hold(payment_id)
        existing_release = self._find_payment_entry(
            payment_id,
            "RELEASE",
            wallet_id=hold.wallet_id,
        )
        if existing_release is not None:
            return existing_release
        if self._find_payment_entry(
            payment_id,
            "CAPTURE",
            wallet_id=hold.wallet_id,
        ) is not None:
            raise InvalidOperation("Cannot release a captured hold")

        return self._append_entry(
            wallet_id=hold.wallet_id,
            payment_id=payment_id,
            entry_type="RELEASE",
            available_delta=hold.held_delta,
            held_delta=-hold.held_delta,
            description=f"Funds released for payment {payment_id}",
        )

    def capture_hold(self, payment_id: UUID) -> LedgerEntry:
        hold = self._lock_payment_hold(payment_id)
        existing_capture = self._find_payment_entry(
            payment_id,
            "CAPTURE",
            wallet_id=hold.wallet_id,
        )
        if existing_capture is not None:
            return existing_capture
        if self._find_payment_entry(
            payment_id,
            "RELEASE",
            wallet_id=hold.wallet_id,
        ) is not None:
            raise InvalidOperation("Cannot capture a released hold")

        return self._append_entry(
            wallet_id=hold.wallet_id,
            payment_id=payment_id,
            entry_type="CAPTURE",
            available_delta=Decimal("0.00"),
            held_delta=-hold.held_delta,
            description=f"Funds captured for payment {payment_id}",
        )

    def block(
        self,
        user_id: UUID,
        reason: str,
        actor_id: UUID,
        until: datetime | None = None,
    ) -> None:
        user = self._lock_user(user_id)
        old_status = user.status
        user.status = "BLOCKED"
        user.blocked_until = until
        self.session.add(
            AuditRecord(
                actor_id=actor_id,
                action="USER_BLOCKED",
                target_ref=str(user_id),
                reason=reason,
                old_value=old_status,
                new_value="BLOCKED",
            )
        )
        self.session.flush()

    def unblock(self, user_id: UUID, actor_id: UUID) -> None:
        user = self._lock_user(user_id)
        old_status = user.status
        user.status = "ACTIVE"
        user.blocked_until = None
        self.session.add(
            AuditRecord(
                actor_id=actor_id,
                action="USER_UNBLOCKED",
                target_ref=str(user_id),
                reason="User unblocked",
                old_value=old_status,
                new_value="ACTIVE",
            )
        )
        self.session.flush()

    def is_blocked(self, user_id: UUID) -> bool:
        user = self.session.scalar(
            select(User)
            .where(User.id == user_id)
            .execution_options(populate_existing=True)
        )
        if user is None:
            raise InvalidOperation("User does not exist")
        return user.status == "BLOCKED" and (
            user.blocked_until is None
            or user.blocked_until > datetime.now(timezone.utc)
        )

    def _lock_wallet(self, wallet_id: UUID) -> Wallet:
        wallet = self.session.scalar(
            select(Wallet)
            .where(Wallet.id == wallet_id)
            .with_for_update()
        )
        if wallet is None:
            raise InvalidOperation("Wallet does not exist")
        return wallet

    def _lock_user(self, user_id: UUID) -> User:
        user = self.session.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if user is None:
            raise InvalidOperation("User does not exist")
        return user

    def _is_user_blocked(self, user: User) -> bool:
        if user.status != "BLOCKED":
            return False
        if user.blocked_until is None:
            return True
        if user.blocked_until <= datetime.now(timezone.utc):
            user.status = "ACTIVE"
            user.blocked_until = None
            self.session.flush()
            return False
        return True

    def _limit_policy_for_user(self, user_id: UUID) -> LimitPolicy | None:
        customer = self.session.get(Customer, user_id)
        if customer is None:
            return None
        policy = self.session.scalar(
            select(LimitPolicy).where(
                LimitPolicy.verification_level == customer.verification_level
            )
        )
        if policy is None:
            raise InvalidOperation(
                f"No limit policy for verification level {customer.verification_level}"
            )
        return policy

    def _daily_holds(self, wallet_id: UUID) -> Decimal:
        now = datetime.now(timezone.utc)
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        statement = select(
            func.coalesce(
                func.sum(LedgerEntry.held_delta),
                Decimal("0.00"),
            )
        ).where(
            LedgerEntry.wallet_id == wallet_id,
            LedgerEntry.entry_type.in_(("HOLD", "RELEASE")),
            LedgerEntry.created_at >= start,
            LedgerEntry.created_at < end,
        )
        return self.session.scalar(statement)

    def _lock_payment_hold(self, payment_id: UUID) -> LedgerEntry:
        hold = self._find_payment_entry(payment_id, "HOLD")
        if hold is None:
            raise InvalidOperation("No hold exists for this payment")

        self._lock_wallet(hold.wallet_id)
        locked_hold = self._find_payment_entry(
            payment_id,
            "HOLD",
            wallet_id=hold.wallet_id,
        )
        if locked_hold is None:
            raise InvalidOperation("No hold exists for this payment")
        return locked_hold

    def _find_payment_entry(
        self,
        payment_id: UUID,
        entry_type: str,
        wallet_id: UUID | None = None,
    ) -> LedgerEntry | None:
        statement = select(LedgerEntry).where(
            LedgerEntry.payment_id == payment_id,
            LedgerEntry.entry_type == entry_type,
        )
        if wallet_id is not None:
            statement = statement.where(LedgerEntry.wallet_id == wallet_id)
        return self.session.scalars(statement).one_or_none()

    def _append_entry(
        self,
        wallet_id: UUID,
        payment_id: UUID,
        entry_type: str,
        available_delta: Decimal,
        held_delta: Decimal,
        description: str,
    ) -> LedgerEntry:
        entry = LedgerEntry(
            wallet_id=wallet_id,
            payment_id=payment_id,
            entry_type=entry_type,
            available_delta=available_delta,
            held_delta=held_delta,
            description=description,
        )
        self.session.add(entry)
        self.session.flush()
        return entry
