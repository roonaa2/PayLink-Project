from decimal import Decimal as D

from app.reconciliation import daily_totals

PAYMENTS = [
    {"date": "2026-12-17", "status": "completed", "amount": D("350.00"), "fee": D("2.50")},
    {"date": "2026-12-17", "status": "completed", "amount": D("100.00"), "fee": D("1.50")},
    {"date": "2026-12-17", "status": "failed", "amount": D("500.00"), "fee": D("2.50")},
    {"date": "2026-12-18", "status": "completed", "amount": D("50.00"), "fee": D("1.00")},
]


def test_only_completed_payments_are_counted_per_day():
    assert daily_totals(PAYMENTS) == {
        "2026-12-17": {"count": 2, "amount": "450.00", "fees": "4.00"},
        "2026-12-18": {"count": 1, "amount": "50.00", "fees": "1.00"},
    }
