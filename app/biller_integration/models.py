from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any


class PaymentStatus(str, Enum):
    COMPLETED = "completed"
    FAILED = "failed"
    ACCEPTED = "accepted"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class InquiryResult:
    biller: str
    customer_reference: str
    amount: Decimal
    currency: str = "EGP"
    details: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            raise TypeError("Inquiry amounts must be Decimal, never float")
        if not self.amount.is_finite() or self.amount < 0:
            raise ValueError("Inquiry amount must be finite and non-negative")


@dataclass(frozen=True)
class PaymentResult:
    biller: str
    biller_reference: str
    status: PaymentStatus
    message: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
