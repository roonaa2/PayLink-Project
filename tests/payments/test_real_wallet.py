"""Payment Processing with Arwa's real wallet: the money moves in the ledger, not in a fake.

Needs PostgreSQL (the shared `session` fixture in tests/conftest.py), like the wallet's own
tests. The biller, catalog and fees are still fakes, so only the wallet connection is new here.
"""
import asyncio
import uuid
from decimal import Decimal

from app.accounts_wallet.models import Customer, LimitPolicy, User
from app.biller_integration.errors import BillerRejected


def reason(payment):
    return payment.history[-1].reason


async def test_completed_payment_is_held_then_captured_in_the_ledger(real):
    user = real.customer("1000.00", phone="01012345678")
    payment = await real.service.pay(real.request(user, "350.00"))
    assert payment.state == "COMPLETED"
    assert real.ledger(payment) == ["CAPTURE", "FEE", "HOLD"]
    balance = real.balance(user)
    assert (balance.available, balance.held) == (Decimal("647.50"), Decimal("0.00"))
    assert real.events[0].phone == "01012345678"


async def test_hard_case_3_refusal_releases_the_hold_in_the_ledger(real):
    user = real.customer("1000.00")
    real.biller.answers = [BillerRejected("Payment exceeds outstanding bill")]
    payment = await real.service.pay(real.request(user))
    assert payment.state == "REFUNDED"
    assert real.ledger(payment) == ["HOLD", "RELEASE"]
    assert real.balance(user).available == Decimal("1000.00")


async def test_not_enough_money_is_rejected_without_a_hold(real):
    user = real.customer("100.00")
    payment = await real.service.pay(real.request(user, "350.00"))
    assert (payment.state, reason(payment)) == ("REJECTED", "Insufficient funds")
    assert real.ledger(payment) == []
    assert real.biller.payments == []


async def test_customer_without_a_wallet_is_rejected(real):
    stranger = User(id=uuid.uuid4())
    payment = await real.service.pay(real.request(stranger))
    assert (payment.state, reason(payment)) == ("REJECTED", "No wallet for this customer")


async def test_blocked_customer_is_rejected(real):
    user = real.customer()
    user.status = "BLOCKED"
    real.db.commit()
    payment = await real.service.pay(real.request(user))
    assert (payment.state, reason(payment)) == ("REJECTED", "User is blocked")


async def test_daily_limit_from_the_wallet_rejects_the_payment(real):
    user = real.customer("10000.00")
    real.db.add(Customer(user_id=user.id, verification_level="BASIC"))
    real.db.add(
        LimitPolicy(
            verification_level="BASIC",
            min_single_payment=Decimal("5.00"),
            max_single_payment=Decimal("10000.00"),
            daily_limit=Decimal("500.00"),
        )
    )
    real.db.commit()
    first = await real.service.pay(real.request(user, "350.00"))
    second = await real.service.pay(real.request(user, "350.00"))
    assert first.state == "COMPLETED"
    assert (second.state, reason(second)) == ("REJECTED", "daily limit exceeded")


async def test_sixth_payment_in_a_minute_is_rejected_and_the_block_is_kept(real):
    user = real.customer("10000.00")
    for _ in range(5):
        assert (await real.service.pay(real.request(user, "10.00"))).state == "COMPLETED"
    sixth = await real.service.pay(real.request(user, "10.00"))
    assert (sixth.state, reason(sixth)) == ("REJECTED", "Velocity limit exceeded")
    real.db.expire_all()
    assert real.db.get(User, user.id).status == "BLOCKED"


async def test_hard_case_4_two_payments_at_once_only_one_fits(real):
    user = real.customer("1000.00")
    payments = await asyncio.gather(
        real.service.pay(real.request(user, "600.00")),
        real.service.pay(real.request(user, "600.00")),
    )
    assert sorted(payment.state for payment in payments) == ["COMPLETED", "REJECTED"]
    assert real.balance(user).available == Decimal("397.50")


async def test_approved_refund_gives_back_the_bill_amount_once(real):
    user = real.customer("1000.00")
    payment = await real.service.pay(real.request(user, "350.00"))
    real.refunds.request(payment.reference, "Paid the wrong meter")
    real.refunds.decide(payment.reference, approve=True, reason="Checked by support")
    assert real.ledger(payment) == ["CAPTURE", "FEE", "HOLD", "REFUND"]
    assert real.balance(user).available == Decimal("997.50")


async def test_commission_and_fee_income_are_credited_in_the_ledger(real):
    agent = real.agent()
    user = real.customer("1000.00")
    payment = await real.service.pay(real.request(user, "350.00", agent=agent))
    assert payment.state == "COMPLETED"
    real.db.expire_all()
    assert real.entries(agent, payment) == [("COMMISSION", Decimal("1.00"))]
    assert real.entries(real.company, payment) == [("FEE", Decimal("1.50"))]
    assert real.balance(agent).available == Decimal("1.00")


async def test_without_an_agent_the_whole_fee_is_paylink_income(real):
    payment = await real.service.pay(real.request(real.customer(), "350.00"))
    real.db.expire_all()
    assert real.entries(real.company, payment) == [("FEE", Decimal("2.50"))]
