"""What Payment Processing needs from the other modules.

The service depends only on these interfaces, so tests pass in fakes and the running app
passes in the real modules (see integrations.py).
"""
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from sqlalchemy.orm import Session


class HoldRefused(Exception):
    """The wallet will not hold this money. The message is the reason we show the customer."""


class InsufficientFunds(HoldRefused):
    """The wallet's available balance does not cover the hold."""

    def __init__(self, reason: str = "Insufficient funds"):
        super().__init__(reason)


@dataclass(frozen=True)
class BillerInfo:
    code: str
    category: str
    min_amount: Decimal
    max_amount: Decimal


class Wallet(Protocol):
    """Owner: Accounts and Wallet. Calls are keyed by payment, so a repeat has no effect."""

    def hold_funds(self, customer_id: uuid.UUID, amount: Decimal, payment_id: uuid.UUID) -> None:
        """Move money from available to held, or raise HoldRefused with the reason."""

    def capture_hold(self, payment_id: uuid.UUID) -> None:
        """The biller was paid: the held money leaves the wallet."""

    def release_hold(self, payment_id: uuid.UUID) -> None:
        """The payment failed: the held money becomes available again."""

    def refund(self, customer_id: uuid.UUID, amount: Decimal, payment_id: uuid.UUID) -> None:
        """Support approved a refund of a completed payment: add the money back."""

    def share_fee(
        self,
        payment_id: uuid.UUID,
        agent_id: uuid.UUID | None,
        agent_share: Decimal,
        paylink_share: Decimal,
    ) -> None:
        """The payment completed: the agent's commission and PayLink's fee income."""


class Accounts(Protocol):
    """Owner: Accounts and Wallet (limits, velocity and blocking)."""

    def refusal_reason(self, customer_id: uuid.UUID, amount: Decimal) -> str | None:
        """None means the customer may pay this amount."""

    def phone_of(self, customer_id: uuid.UUID) -> str: ...

    def is_agent(self, agent_id: uuid.UUID) -> bool: ...


class Catalog(Protocol):
    """Owner: Biller Catalog."""

    def find_active(self, biller_code: str) -> BillerInfo | None: ...


class Fees(Protocol):
    """Owner: Fees and Commissions."""

    def fee_for(self, biller: BillerInfo, amount: Decimal) -> Decimal: ...

    def commission_on(self, fee: Decimal) -> Decimal:
        """The agent's share of a fee (40% in the configuration)."""


@dataclass(frozen=True)
class Modules:
    """The other modules, all working inside one database transaction."""

    wallet: Wallet
    accounts: Accounts
    catalog: Catalog
    fees: Fees


ConnectModules = Callable[[Session], Modules]
