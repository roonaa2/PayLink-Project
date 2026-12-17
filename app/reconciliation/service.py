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