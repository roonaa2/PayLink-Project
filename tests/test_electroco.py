from decimal import Decimal

import pytest

from app.biller_integration.electroco import (
    egp_to_piasters,
    piasters_to_egp,
    sign_payload,
)


def test_egp_piaster_conversion_is_exact():
    assert egp_to_piasters(Decimal("350.00")) == 35000
    assert egp_to_piasters(Decimal("2.55")) == 255
    assert piasters_to_egp(255) == Decimal("2.55")
    assert piasters_to_egp(35000) == Decimal("350.00")


def test_float_is_rejected():
    with pytest.raises(TypeError):
        egp_to_piasters(2.55)


def test_signature_is_stable_and_sensitive_to_payload():
    a = {"amount_piasters": 35000, "account_id": "M1"}
    b = {"account_id": "M1", "amount_piasters": 35000}
    assert sign_payload(a, "secret") == sign_payload(b, "secret")
    assert sign_payload(a, "secret") != sign_payload(a, "other")
