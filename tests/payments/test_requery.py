"""FR-13: an Unknown payment is re-queried after 1, 5 and 15 minutes, never auto-refunded."""
import asyncio
import os
from decimal import Decimal

import pytest

from app.biller_integration.errors import BillerRejected, BillerTimeout
from app.biller_integration.models import PaymentStatus
from app.payments.commands import PaymentCommand, run, run_due_commands


@pytest.fixture
async def unknown(paylink):
    """A payment whose biller did not answer, so its money is still held."""
    paylink.biller.answers = [BillerTimeout("no answer")]
    payment = await paylink.service.pay(paylink.request("350.00"))
    assert payment.state == "UNKNOWN"
    return payment.reference


async def state_after(paylink, reference, **time):
    paylink.wait(**time)
    await run_due_commands(paylink.service)
    return paylink.service.get(reference).state


async def test_biller_is_asked_after_1_5_and_15_minutes_and_not_again(paylink, unknown):
    asked = []
    for minute in range(1, 41):
        before = len(paylink.biller.queries)
        await state_after(paylink, unknown, minutes=1)
        if len(paylink.biller.queries) > before:
            asked.append(minute)
    assert len(asked) == 3
    # The clock also runs a few real milliseconds, so a check may land one minute later.
    assert [asked[0] in (1, 2), asked[1] in (5, 6, 7), asked[2] in (15, 16, 17, 18)] == [True] * 3


async def test_still_unclear_after_three_tries_waits_for_reconciliation(paylink, unknown):
    for _ in range(5):
        state = await state_after(paylink, unknown, minutes=20)
    assert state == "UNKNOWN"
    assert len(paylink.biller.queries) == 3
    assert paylink.wallet.held == Decimal("352.50")


async def test_biller_says_paid(paylink, unknown):
    paylink.biller.answers = [PaymentStatus.COMPLETED]
    assert await state_after(paylink, unknown, minutes=2) == "COMPLETED"
    assert paylink.wallet.held == 0
    assert paylink.wallet.available == Decimal("647.50")


async def test_biller_says_not_paid(paylink, unknown):
    paylink.biller.answers = [PaymentStatus.FAILED]
    assert await state_after(paylink, unknown, minutes=2) == "REFUNDED"
    assert paylink.wallet.available == Decimal("1000.00")


async def test_a_refused_question_is_not_a_refused_payment(paylink, unknown):
    # The biller rejected our status request. That says nothing about the payment itself.
    paylink.biller.answers = [BillerRejected("bad status request")]
    assert await state_after(paylink, unknown, minutes=2) == "UNKNOWN"
    assert paylink.wallet.held == Decimal("352.50")


async def test_missing_callback_becomes_unknown_and_is_then_asked(paylink):
    paylink.biller.answers = [PaymentStatus.ACCEPTED]
    payment = await paylink.service.pay(paylink.request())
    assert await state_after(paylink, payment.reference, minutes=1) == "SENT_TO_BILLER"
    assert await state_after(paylink, payment.reference, minutes=5) == "UNKNOWN"
    paylink.biller.answers = [PaymentStatus.COMPLETED]
    assert await state_after(paylink, payment.reference, minutes=2) == "COMPLETED"


async def test_one_broken_payment_does_not_stop_the_others(paylink, unknown):
    other = await paylink.service.pay(paylink.request("100.00"))
    paylink.biller.answers = [RuntimeError("bug in an adapter"), PaymentStatus.COMPLETED]
    paylink.wait(minutes=2)
    await run_due_commands(paylink.service)
    states = {paylink.service.get(ref).state for ref in (unknown, other.reference)}
    assert states == {"UNKNOWN", "COMPLETED"}


async def test_the_runner_continues_after_a_command_that_fails(paylink):
    done = []

    class Broken(PaymentCommand):
        async def execute(self):
            raise RuntimeError("bug")

    class Works(PaymentCommand):
        async def execute(self):
            done.append(self.reference)

    await run([Broken(paylink.service, "A"), Works(paylink.service, "B")])
    assert done == ["B"]


@pytest.mark.skipif(
    not (os.getenv("TEST_DATABASE_URL") or os.getenv("PAYLINK_TEST_DATABASE_URL")),
    reason="needs PostgreSQL: set TEST_DATABASE_URL",
)
async def test_two_server_processes_do_not_ask_about_the_same_payment(paylink, unknown):
    paylink.biller.delay = 0.02
    paylink.wait(minutes=2)
    await asyncio.gather(*(run_due_commands(paylink.service) for _ in range(4)))
    assert len(paylink.biller.queries) == 1
    assert paylink.service.get(unknown).retry_count == 1
