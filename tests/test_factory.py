import pytest

from app.biller_integration.base import BillerAdapter
from app.biller_integration.factory import BillerFactory, build_biller_factory
from app.biller_integration.retry_policy import UnknownPaymentRetryPolicy


class FakeAdapter(BillerAdapter):
    async def inquire(self, customer_reference):
        raise NotImplementedError

    async def pay(self, customer_reference, amount, payment_reference):
        raise NotImplementedError


def test_factory_returns_registered_adapter():
    adapter = FakeAdapter()
    factory = BillerFactory({"electroco": adapter})
    assert factory.get("ELECTROCO") is adapter


def test_hard_case_8_registers_new_biller_without_changing_existing_adapters():
    old = FakeAdapter()
    new = FakeAdapter()
    factory = BillerFactory({"ELECTROCO": old})
    factory.register("NEWBILLER", new)
    assert factory.get("ELECTROCO") is old
    assert factory.get("NEWBILLER") is new
    assert factory.codes() == ("ELECTROCO", "NEWBILLER")


def test_factory_rejects_unknown_and_duplicate_billers():
    factory = BillerFactory({"AQUACO": FakeAdapter()})
    with pytest.raises(ValueError):
        factory.get("NOT-REGISTERED")
    with pytest.raises(ValueError):
        factory.register("AQUACO", FakeAdapter())


def test_build_biller_factory_registers_all_default_billers():
    factory = build_biller_factory()
    assert factory.codes() == ("AQUACO", "ELECTROCO", "TOPUPNET")


def test_assignment_unknown_retry_schedule():
    policy = UnknownPaymentRetryPolicy()
    assert policy.delays_seconds == (60, 300, 900)
    assert policy.max_requeries == 3
