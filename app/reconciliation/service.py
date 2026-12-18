"""Compare a biller's settlement file with PayLink's own records."""
import csv
from decimal import Decimal
from io import StringIO


def reconcile(ours: dict[str, Decimal], settlement_csv: str) -> dict:
    rows = csv.DictReader(StringIO(settlement_csv))
    theirs = {row["reference"]: Decimal(row["amount"]) for row in rows}
    return {
        "missing_in_file": sorted(ours.keys() - theirs.keys()),
        "missing_in_paylink": sorted(theirs.keys() - ours.keys()),
        "amount_mismatch": [
            {"reference": ref, "paylink": str(ours[ref]), "biller": str(theirs[ref])}
            for ref in sorted(ours.keys() & theirs.keys())
            if ours[ref] != theirs[ref]
        ],
    }


def daily_totals(payments: list[dict]) -> dict:
    """Count, amount and fees per day, for completed payments only (FR-28)."""
    days: dict[str, dict] = {}
    for payment in payments:
        if payment["status"] != "completed":
            continue
        day = days.setdefault(
            payment["date"], {"count": 0, "amount": Decimal("0.00"), "fees": Decimal("0.00")}
        )
        day["count"] += 1
        day["amount"] += payment["amount"]
        day["fees"] += payment["fee"]
    return {
        date: {"count": d["count"], "amount": str(d["amount"]), "fees": str(d["fees"])}
        for date, d in sorted(days.items())
    }
