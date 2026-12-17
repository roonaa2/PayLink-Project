from abc import ABC, abstractmethod
from decimal import Decimal

from .models import InquiryResult, PaymentResult


class BillerAdapter(ABC):
    """Protocol-independent interface consumed by Payment Processing."""

    @abstractmethod
    async def inquire(self, customer_reference: str) -> InquiryResult:
        raise NotImplementedError

    @abstractmethod
    async def pay(
        self,
        customer_reference: str,
        amount: Decimal,
        payment_reference: str,
    ) -> PaymentResult:
        raise NotImplementedError

    async def query_payment_status(self, payment_reference: str) -> PaymentResult:
        """Re-query an existing payment when its state is Unknown (FR-13)."""
        raise NotImplementedError("Status re-query is not supported by this adapter")

    async def close(self) -> None:
        """Hook for adapters that own long-lived resources."""
