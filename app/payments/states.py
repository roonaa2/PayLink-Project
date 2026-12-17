"""The payment life cycle (section 2.5 of the brief) as the State pattern.

Each state is a class. The base class refuses every action, and a state overrides only the
actions it allows, returning the next state. So an illegal move is refused by default.
"""
from enum import StrEnum


class PaymentState(StrEnum):
    INITIATED = "INITIATED"
    REJECTED = "REJECTED"
    FUNDS_HELD = "FUNDS_HELD"
    SENT_TO_BILLER = "SENT_TO_BILLER"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"
    REFUNDED = "REFUNDED"


class InvalidTransition(Exception):
    """Someone asked for a move that the life cycle does not allow."""


class State:
    """Default behaviour: refuse everything."""

    name: PaymentState
    is_final = False

    def hold_funds(self) -> PaymentState:
        return self._refuse("hold funds")

    def reject(self) -> PaymentState:
        return self._refuse("reject")

    def send_to_biller(self) -> PaymentState:
        return self._refuse("send to biller")

    def complete(self) -> PaymentState:
        return self._refuse("complete")

    def fail(self) -> PaymentState:
        return self._refuse("fail")

    def mark_unknown(self) -> PaymentState:
        return self._refuse("mark unknown")

    def refund(self) -> PaymentState:
        return self._refuse("refund")

    def _refuse(self, action: str) -> PaymentState:
        raise InvalidTransition(f"cannot {action} a payment in {self.name}")


class Initiated(State):
    name = PaymentState.INITIATED

    def hold_funds(self) -> PaymentState:
        return PaymentState.FUNDS_HELD

    def reject(self) -> PaymentState:
        return PaymentState.REJECTED


class FundsHeld(State):
    name = PaymentState.FUNDS_HELD

    def send_to_biller(self) -> PaymentState:
        return PaymentState.SENT_TO_BILLER


class SentToBiller(State):
    name = PaymentState.SENT_TO_BILLER

    def complete(self) -> PaymentState:
        return PaymentState.COMPLETED

    def fail(self) -> PaymentState:
        return PaymentState.FAILED

    def mark_unknown(self) -> PaymentState:
        return PaymentState.UNKNOWN


class Unknown(State):
    """We do not know if the biller was paid, so there is no refund() here."""

    name = PaymentState.UNKNOWN

    def complete(self) -> PaymentState:
        return PaymentState.COMPLETED

    def fail(self) -> PaymentState:
        return PaymentState.FAILED


class Failed(State):
    name = PaymentState.FAILED

    def refund(self) -> PaymentState:
        return PaymentState.REFUNDED


class Completed(State):
    name = PaymentState.COMPLETED
    is_final = True


class Rejected(State):
    name = PaymentState.REJECTED
    is_final = True


class Refunded(State):
    name = PaymentState.REFUNDED
    is_final = True


STATES: dict[str, State] = {
    state.name: state
    for state in (
        Initiated(), FundsHeld(), SentToBiller(), Unknown(),
        Failed(), Completed(), Rejected(), Refunded(),
    )
}
