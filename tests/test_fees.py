from datetime import date
from decimal import Decimal as D

import pytest

from app.fees import commission, load_config, quote_fee

TODAY = date(2026, 12, 16)


@pytest.fixture
def config():
    return load_config("app/fees/fees_config.json")


@pytest.mark.parametrize("category, amount, expected", [
    ("electricity", "350.00", "2.50"),
    ("water", "90.00", "2.50"),
    ("mobile", "100.00", "1.50"),
    ("mobile", "50.00", "1.00"),    # minimum fee
    ("mobile", "99.00", "1.49"),    # 1.485 rounds half up
    ("internet", "200.00", "2.00"),
    ("internet", "200.01", "4.00"),
])
def test_fee_rules(config, category, amount, expected):
    assert quote_fee(config, "any", category, D(amount), TODAY) == D(expected)


@pytest.mark.parametrize("biller, day, expected", [
    ("electroco", date(2026, 12, 1), "0.00"),   # first day
    ("electroco", date(2026, 12, 31), "0.00"),  # last day
    ("electroco", date(2027, 1, 1), "2.50"),    # ended
    ("aquaco", date(2026, 12, 16), "2.50"),     # other biller
])
def test_promotion(config, biller, day, expected):
    config["promotion"] = {"biller": "electroco", "start": "2026-12-01", "end": "2026-12-31"}
    assert quote_fee(config, biller, "electricity", D(350), day) == D(expected)


def test_agent_commission_is_40_percent_of_fee(config):
    assert commission(config, D("2.50")) == D("1.00")


def test_float_amount_is_refused(config):
    with pytest.raises(TypeError):
        quote_fee(config, "any", "mobile", 99.0, TODAY)