"""FR-10: a repeated request returns the original result and never charges twice."""
import asyncio
import os
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.biller_integration.models import PaymentStatus
from app.payments.models import Payment
from app.payments.service import IdempotencyConflict


def count_payments(paylink):
    with paylink.sessions() as db:
        return db.scalar(select(func.count()).select_from(Payment))


async def test_hard_case_1_duplicate_request_is_charged_once(paylink):
    request = paylink.request("350.00", key="K1")
    first = await paylink.service.pay(request)
    second = await paylink.service.pay(request)
    assert second.reference == first.reference
    assert second.state == "COMPLETED"
    assert count_payments(paylink) == 1
    assert len(paylink.biller.payments) == 1
    assert paylink.wallet.available == Decimal("647.50")


async def test_repeat_while_waiting_for_the_biller_starts_nothing_new(paylink):
    paylink.biller.answers = [PaymentStatus.ACCEPTED]
    request = paylink.request(key="K1")
    first = await paylink.service.pay(request)
    second = await paylink.service.pay(request)
    assert (second.reference, second.state) == (first.reference, "SENT_TO_BILLER")
    assert len(paylink.biller.payments) == 1


async def test_same_key_with_another_amount_is_a_conflict(paylink):
    await paylink.service.pay(paylink.request("350.00", key="K1"))
    with pytest.raises(IdempotencyConflict):
        await paylink.service.pay(paylink.request("100.00", key="K1"))
    assert count_payments(paylink) == 1


async def test_another_customer_cannot_read_a_payment_by_reusing_its_key(paylink):
    await paylink.service.pay(paylink.request(key="K1"))
    with pytest.raises(IdempotencyConflict):
        await paylink.service.pay(paylink.request(key="K1", customer_id=uuid.uuid4()))


@pytest.mark.skipif(
    not (os.getenv("TEST_DATABASE_URL") or os.getenv("PAYLINK_TEST_DATABASE_URL")),
    reason="needs PostgreSQL: set TEST_DATABASE_URL",
)
async def test_ten_identical_requests_at_the_same_moment_are_charged_once(paylink):
    request = paylink.request("350.00", key="K1")
    payments = await asyncio.gather(*(paylink.service.pay(request) for _ in range(10)))
    assert len({payment.reference for payment in payments}) == 1
    assert count_payments(paylink) == 1
    assert len(paylink.biller.payments) == 1
    assert paylink.wallet.available == Decimal("647.50")
