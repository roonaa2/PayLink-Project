"""FR-9, FR-12 and FR-13: hold first, then ask the biller, then capture or release."""
import uuid
from decimal import Decimal

import pytest

from app.biller_integration.errors import BillerRejected, BillerUnavailable
from app.biller_integration.models import PaymentStatus
from app.payments.service import BillerNotFound, Outcome, PaymentNotFound


def states_of(payment):
    return [change.to_state for change in payment.history]


async def test_successful_payment(paylink):
    payment = await paylink.service.pay(paylink.request("350.00"))
    assert (payment.fee, payment.total) == (Decimal("2.50"), Decimal("352.50"))
    assert states_of(payment) == ["INITIATED", "FUNDS_HELD", "SENT_TO_BILLER", "COMPLETED"]
    assert paylink.wallet.available == Decimal("647.50")
    assert paylink.wallet.held == 0
    assert paylink.events[0].status == "completed"


async def test_not_enough_money_is_rejected_and_the_biller_is_not_called(paylink):
    payment = await paylink.service.pay(paylink.request("999.00"))
    assert payment.state == "REJECTED"
    assert payment.history[-1].reason == "Insufficient funds"
    assert paylink.wallet.available == Decimal("1000.00")
    assert paylink.biller.payments == []


async def test_refused_by_limits_is_rejected_and_no_money_is_held(paylink):
    paylink.accounts.refusal = "Daily limit reached"
    payment = await paylink.service.pay(paylink.request())
    assert payment.state == "REJECTED"
    assert payment.history[-1].reason == "Daily limit reached"
    assert paylink.wallet.available == Decimal("1000.00")


async def test_amount_outside_the_biller_limits_is_rejected(paylink):
    payment = await paylink.service.pay(paylink.request("4.99"))
    assert payment.state == "REJECTED"


async def test_hard_case_2_slow_biller_becomes_unknown_and_money_stays_held(paylink):
    # The brief's 12 s answer against a 10 s timeout, scaled down 100 times.
    paylink.biller.delay = 0.12
    payment = await paylink.service.pay(paylink.request("350.00"))
    assert payment.state == "UNKNOWN"
    assert paylink.wallet.held == Decimal("352.50")
    assert paylink.wallet.available == Decimal("647.50")
    assert "REFUNDED" not in states_of(payment)


async def test_biller_connection_error_is_unknown_not_failed(paylink):
    paylink.biller.answers = [BillerUnavailable("connection lost")]
    payment = await paylink.service.pay(paylink.request())
    assert payment.state == "UNKNOWN"
    assert paylink.wallet.held == Decimal("352.50")


async def test_hard_case_3_refusal_releases_the_money_and_tells_the_customer_why(paylink):
    paylink.biller.answers = [BillerRejected("Payment exceeds outstanding bill")]
    payment = await paylink.service.pay(paylink.request("350.00"))
    assert states_of(payment)[-2:] == ["FAILED", "REFUNDED"]
    assert paylink.wallet.available == Decimal("1000.00")
    assert paylink.wallet.held == 0
    assert "Payment exceeds outstanding bill" in paylink.events[0].status


async def test_accepted_waits_for_the_callback(paylink):
    paylink.biller.answers = [PaymentStatus.ACCEPTED]
    payment = await paylink.service.pay(paylink.request())
    assert payment.state == "SENT_TO_BILLER"
    done = paylink.service.apply_outcome(
        payment.reference, Outcome(PaymentStatus.COMPLETED, "callback")
    )
    assert done.state == "COMPLETED"
    assert paylink.wallet.held == 0


async def test_late_failed_message_does_not_change_a_completed_payment(paylink, caplog):
    payment = await paylink.service.pay(paylink.request())
    again = paylink.service.apply_outcome(
        payment.reference, Outcome(PaymentStatus.FAILED, "late")
    )
    assert again.state == "COMPLETED"
    assert paylink.wallet.available == Decimal("647.50")
    assert "ignored" in caplog.text


async def test_broken_broker_does_not_break_the_payment(paylink):
    def broken(event):
        raise ConnectionError("broker is down")

    paylink.service.notify = broken
    payment = await paylink.service.pay(paylink.request())
    assert payment.state == "COMPLETED"


async def test_unknown_biller_creates_no_payment(paylink):
    with pytest.raises(BillerNotFound):
        await paylink.service.pay(paylink.request(biller_code="NOPE"))
    assert paylink.wallet.available == Decimal("1000.00")


def test_outcome_for_a_missing_payment(paylink):
    with pytest.raises(PaymentNotFound):
        paylink.service.apply_outcome("PL-NOPE", Outcome(PaymentStatus.COMPLETED, ""))


# Fees and commission on completion (business rule: agent gets 40% of the fee).


async def test_agent_gets_40_percent_of_the_fee_and_paylink_the_rest(paylink):
    agent = uuid.uuid4()
    paylink.accounts.agents = {agent}
    payment = await paylink.service.pay(paylink.request("350.00", agent_id=agent))
    assert payment.state == "COMPLETED"
    assert payment.agent_id == agent
    assert paylink.wallet.fee_shares == [(agent, Decimal("1.00"), Decimal("1.50"))]


async def test_without_an_agent_paylink_keeps_the_whole_fee(paylink):
    await paylink.service.pay(paylink.request("350.00"))
    assert paylink.wallet.fee_shares == [(None, Decimal("0.00"), Decimal("2.50"))]


async def test_a_failed_payment_shares_no_fee(paylink):
    paylink.biller.answers = [BillerRejected("Account closed")]
    await paylink.service.pay(paylink.request())
    assert paylink.wallet.fee_shares == []


async def test_an_unknown_agent_is_rejected(paylink):
    payment = await paylink.service.pay(paylink.request(agent_id=uuid.uuid4()))
    assert (payment.state, payment.history[-1].reason) == ("REJECTED", "Unknown agent")
    assert paylink.wallet.available == Decimal("1000.00")
