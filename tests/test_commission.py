from decimal import Decimal as D

from app.fees import load_config, pay_commission

CONFIG = load_config("app/fees/config.json")


class FakeWallet:
    def __init__(self):
        self.calls = []

    def credit_commission(self, agent_id, amount, payment_id):
        self.calls.append((agent_id, amount, payment_id))


def test_agent_gets_40_percent_of_the_fee():
    wallet = FakeWallet()
    assert pay_commission(wallet, CONFIG, "A1", D("2.50"), "P1") == D("1.00")
    assert wallet.calls == [("A1", D("1.00"), "P1")]


def test_no_agent_means_no_commission():
    wallet = FakeWallet()
    assert pay_commission(wallet, CONFIG, None, D("2.50"), "P1") == D("0.00")
    assert wallet.calls == []


def test_zero_fee_pays_nothing():
    wallet = FakeWallet()
    pay_commission(wallet, CONFIG, "A1", D("0.00"), "P1")
    assert wallet.calls == []
