from decimal import Decimal as D

from app.reconciliation import reconcile

OURS = {"P1": D("350.00"), "P2": D("100.00"), "P3": D("200.00")}


def test_matching_file_has_no_differences():
    file = "reference,amount\nP1,350.00\nP2,100.00\nP3,200.00\n"
    assert reconcile(OURS, file) == {
        "missing_in_file": [],
        "missing_in_paylink": [],
        "amount_mismatch": [],
    }


def test_settlement_mismatch_is_reported():
    # Hard case 7: one missing on each side and one wrong amount.
    file = "reference,amount\nP1,350.00\nP2,90.00\nP9,50.00\n"
    assert reconcile(OURS, file) == {
        "missing_in_file": ["P3"],
        "missing_in_paylink": ["P9"],
        "amount_mismatch": [{"reference": "P2", "paylink": "100.00", "biller": "90.00"}],
    }