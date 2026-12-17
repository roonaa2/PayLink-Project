from dataclasses import dataclass


@dataclass(frozen=True)
class UnknownPaymentRetryPolicy:
    """Re-query delays from the brief; scheduling/state changes belong to Payment Processing."""

    delays_seconds: tuple[int, ...] = (60, 300, 900)

    def __post_init__(self) -> None:
        if self.delays_seconds != (60, 300, 900):
            raise ValueError("The assignment retry schedule is fixed at 1, 5 and 15 minutes")

    @property
    def max_requeries(self) -> int:
        return len(self.delays_seconds)
