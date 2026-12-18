"""Night reconciliation with PayLink's real payments (brief 2.2 step 9, 2.5, hard case 7)."""
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from io import StringIO

from app.payments.states import PaymentState

BAD_FILE = "settlement file must have reference,amount columns"
FAILED_HERE = {PaymentState.FAILED, PaymentState.REFUNDED}


def read_settlement(settlement_csv: str) -> dict[str, Decimal]:
    """reference -> amount. ValueError if the file is not in that shape."""
    rows = csv.DictReader(StringIO(settlement_csv))
    if not {"reference", "amount"} <= set(rows.fieldnames or ()):
        raise ValueError(BAD_FILE)
    try:
        return {row["reference"].strip(): Decimal(row["amount"]) for row in rows}
    except (InvalidOperation, AttributeError) as error:
        raise ValueError(BAD_FILE) from error


def reconcile_settlement(payments, biller_code: str, day: date, settlement_csv: str) -> dict:
    """Settle Unknown payments from the biller's file, then compare the file with our records.

    payments is the PaymentService. Listed in the file -> the biller was paid -> Completed.
    Not listed -> the biller never took it -> Failed, and the held money goes back.
    """
    theirs = read_settlement(settlement_csv)
    settled = []
    for record in payments.records_for_day(day, biller_code):
        if record.state == PaymentState.UNKNOWN:
            paid = record.reference in theirs
            reason = "Listed in the settlement file" if paid else "Not in the settlement file"
            payment = payments.settle_unknown(record.reference, paid, reason)
            settled.append({"reference": record.reference, "state": payment.state})

    records = payments.records_for_day(day, biller_code)  # read again: states have changed
    ours = {r.reference: r for r in records}
    completed = {r.reference: r.amount for r in records if r.state == PaymentState.COMPLETED}
    both = sorted(completed.keys() & theirs.keys())
    mismatch = [
        {"reference": ref, "paylink": str(completed[ref]), "biller": str(theirs[ref])}
        for ref in both
        if completed[ref] != theirs[ref]
    ]
    return {
        "matched": len(both) - len(mismatch),
        "settled_unknown": settled,
        "missing_in_file": sorted(completed.keys() - theirs.keys()),
        "missing_in_paylink": sorted(theirs.keys() - ours.keys()),
        "amount_mismatch": mismatch,
        # Hard case 7: we refunded the customer, but the biller says it was paid. Support decides.
        "failed_here_but_paid": sorted(
            ref for ref in theirs.keys() & ours.keys() if ours[ref].state in FAILED_HERE
        ),
    }
