from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounts_wallet.models import LedgerEntry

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
