"""FR-11: a payment only moves along the life cycle in section 2.5 of the brief."""
import pytest

from app.payments.models import Payment
from app.payments.states import InvalidTransition, PaymentState

# The steps that bring a new payment to each state.
PATH_TO = {
    PaymentState.INITIATED: [],
    PaymentState.REJECTED: ["reject"],
    PaymentState.FUNDS_HELD: ["hold_funds"],
    PaymentState.SENT_TO_BILLER: ["hold_funds", "send_to_biller"],
    PaymentState.COMPLETED: ["hold_funds", "send_to_biller", "complete"],
    PaymentState.FAILED: ["hold_funds", "send_to_biller", "fail"],
    PaymentState.UNKNOWN: ["hold_funds", "send_to_biller", "mark_unknown"],
    PaymentState.REFUNDED: ["hold_funds", "send_to_biller", "fail", "refund"],
}

# The nine allowed moves. Every other (state, action) pair must be refused.
ALLOWED = {
    (PaymentState.INITIATED, "hold_funds"): PaymentState.FUNDS_HELD,
    (PaymentState.INITIATED, "reject"): PaymentState.REJECTED,
    (PaymentState.FUNDS_HELD, "send_to_biller"): PaymentState.SENT_TO_BILLER,
    (PaymentState.SENT_TO_BILLER, "complete"): PaymentState.COMPLETED,
    (PaymentState.SENT_TO_BILLER, "fail"): PaymentState.FAILED,
    (PaymentState.SENT_TO_BILLER, "mark_unknown"): PaymentState.UNKNOWN,
    (PaymentState.UNKNOWN, "complete"): PaymentState.COMPLETED,
    (PaymentState.UNKNOWN, "fail"): PaymentState.FAILED,
    (PaymentState.FAILED, "refund"): PaymentState.REFUNDED,
}
ACTIONS = ["hold_funds", "reject", "send_to_biller", "complete", "fail", "mark_unknown", "refund"]
FORBIDDEN = [
    (state, action) for state in PaymentState for action in ACTIONS if (state, action) not in ALLOWED
]


def payment_in(state: PaymentState) -> Payment:
    payment = Payment.start(reference="PL-TEST")
    for action in PATH_TO[state]:
        getattr(payment, action)("test setup")
    assert payment.state == state
    return payment


def test_a_new_payment_is_initiated():
    assert payment_in(PaymentState.INITIATED).state == PaymentState.INITIATED


@pytest.mark.parametrize(("start", "action"), ALLOWED)
def test_allowed_moves(start, action):
    payment = payment_in(start)
    getattr(payment, action)("because")
    assert payment.state == ALLOWED[start, action]


@pytest.mark.parametrize(("start", "action"), FORBIDDEN)
def test_forbidden_moves_are_refused_and_change_nothing(start, action):
    payment = payment_in(start)
    history_before = len(payment.history)
    with pytest.raises(InvalidTransition):
        getattr(payment, action)("because")
    assert payment.state == start
    assert len(payment.history) == history_before


def test_only_completed_rejected_and_refunded_are_final():
    final = {state for state in PaymentState if payment_in(state).is_final}
    assert final == {PaymentState.COMPLETED, PaymentState.REJECTED, PaymentState.REFUNDED}


def test_every_change_is_recorded_in_the_history():
    payment = payment_in(PaymentState.FUNDS_HELD)
    payment.send_to_biller("request sent")
    assert [(c.from_state, c.to_state) for c in payment.history] == [
        (None, "INITIATED"),
        ("INITIATED", "FUNDS_HELD"),
        ("FUNDS_HELD", "SENT_TO_BILLER"),
    ]
    assert payment.history[-1].reason == "request sent"
    assert payment.history[-1].changed_at is not None
