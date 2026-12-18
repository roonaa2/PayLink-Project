"""Night reconciliation with real payments (brief 2.2 step 9, 2.5 and hard case 7), on PostgreSQL.

Unknown -> Completed when the settlement file lists the payment; Unknown -> Failed (then Refunded)
when it does not. A payment we have as Failed but the biller lists is flagged for support.
"""
from datetime import UTC, datetime
from decimal import Decimal

from app.biller_integration.errors import BillerRejected
from app.biller_integration.models import PaymentStatus
from app.reconciliation.models import ReconciliationReport
from app.reconciliation.runner import reconcile_settlement
from app.reconciliation.worker import process

TODAY = datetime.now(UTC).date()


async def make_payments(real):
    """One payment of each kind, all ElectroCo, all today."""
    user = real.customer("5000.00")
    done = await real.service.pay(real.request(user, "100.00"))
    real.biller.answers = [BillerRejected("Account closed")]
    failed = await real.service.pay(real.request(user, "50.00"))
    real.biller.answers, real.biller.delay = [PaymentStatus.COMPLETED], 0.12  # too slow: UNKNOWN
    paid_unknown = await real.service.pay(real.request(user, "70.00"))
    unpaid_unknown = await real.service.pay(real.request(user, "80.00"))
    assert [p.state for p in (done, failed, paid_unknown, unpaid_unknown)] == [
        "COMPLETED", "REFUNDED", "UNKNOWN", "UNKNOWN"
    ]
    return user, done, failed, paid_unknown, unpaid_unknown


def settlement(*lines):
    return "reference,amount\n" + "".join(f"{ref},{amount}\n" for ref, amount in lines)


async def test_the_settlement_file_settles_unknown_payments_and_flags_hard_case_7(real):
    user, done, failed, paid_unknown, unpaid_unknown = await make_payments(real)
    file = settlement(
        (done.reference, "100.00"),
        (failed.reference, "50.00"),  # we refunded it, but the biller says it was paid
        (paid_unknown.reference, "70.00"),
        ("PL-NOT-OURS", "10.00"),
    )

    report = reconcile_settlement(real.service, "ELECTROCO", TODAY, file)

    assert report["settled_unknown"] == [
        {"reference": paid_unknown.reference, "state": "COMPLETED"},
        {"reference": unpaid_unknown.reference, "state": "REFUNDED"},
    ]
    assert report["failed_here_but_paid"] == [failed.reference]
    assert report["missing_in_paylink"] == ["PL-NOT-OURS"]
    assert report["missing_in_file"] == []
    assert report["amount_mismatch"] == []
    balance = real.balance(user)
    assert (balance.available, balance.held) == (Decimal("4825.00"), Decimal("0.00"))


async def test_a_completed_payment_missing_from_the_file_is_reported_not_changed(real):
    _, done, *_ = await make_payments(real)
    report = reconcile_settlement(real.service, "ELECTROCO", TODAY, settlement())
    assert report["missing_in_file"] == [done.reference]
    assert real.service.get(done.reference).state == "COMPLETED"


async def test_the_worker_saves_the_report_and_a_bad_file_fails_cleanly(real):
    _, done, *_ = await make_payments(real)
    good = ReconciliationReport(
        biller_code="ELECTROCO", settlement_date=TODAY,
        settlement_csv=settlement((done.reference, "100.00")), status="PENDING",
    )
    bad = ReconciliationReport(
        biller_code="ELECTROCO", settlement_date=TODAY, settlement_csv="wrong\n1\n", status="PENDING"
    )
    real.db.add_all([good, bad])
    real.db.commit()
    sessions = real.service.sessions

    process(good.id, sessions, real.service)
    process(bad.id, sessions, real.service)
    process(good.id, sessions, real.service)  # delivered twice by the broker: nothing changes

    real.db.expire_all()
    good, bad = real.db.get(ReconciliationReport, good.id), real.db.get(ReconciliationReport, bad.id)
    assert good.status == "DONE" and good.result["missing_in_file"] == []
    assert bad.status == "FAILED" and "reference,amount" in bad.error
