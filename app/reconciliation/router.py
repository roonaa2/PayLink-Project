import datetime as dt
import logging
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db

from .broker import publish_settlement
from .models import ReconciliationReport, utc_now
from .runner import BAD_FILE, read_settlement
from .service import daily_totals, reconcile

log = logging.getLogger("reconciliation")

router = APIRouter(prefix="/reconciliation", tags=["Reconciliation"])


class ReconciliationRequest(BaseModel):
    # Until the Payments module supplies them, our records come in the request.
    records: dict[str, Decimal]
    settlement_csv: str


@router.post("")
def run_reconciliation(request: ReconciliationRequest):
    try:
        return reconcile(request.records, request.settlement_csv)
    except (KeyError, ArithmeticError, ValueError) as error:
        raise HTTPException(422, "settlement file must have reference,amount columns") from error


class PaymentRecord(BaseModel):
    date: str
    status: str
    amount: Decimal
    fee: Decimal


# TODO: the Payments module should supply these records (FR-28).
@router.post("/daily-totals")
def get_daily_totals(payments: list[PaymentRecord]):
    return daily_totals([payment.model_dump() for payment in payments])


class SettlementIn(BaseModel):
    biller_code: str
    date: dt.date
    settlement_csv: str


class ReportOut(BaseModel):
    id: int
    biller_code: str
    settlement_date: dt.date
    status: str
    result: dict | None
    error: str | None
    created_at: dt.datetime
    finished_at: dt.datetime | None


Db = Annotated[Session, Depends(get_db)]


@router.post("/settlements", status_code=202)
def send_settlement(settlement: SettlementIn, db: Db):
    """Save the biller's file and queue it. The worker checks it against our real payments."""
    try:
        read_settlement(settlement.settlement_csv)
    except ValueError as error:
        raise HTTPException(422, BAD_FILE) from error
    report = ReconciliationReport(
        biller_code=settlement.biller_code.upper(),
        settlement_date=settlement.date,
        settlement_csv=settlement.settlement_csv,
        status="PENDING",
    )
    db.add(report)
    db.commit()
    try:
        publish_settlement(report.id)
    except Exception:
        log.exception("settlement %s could not reach the broker", report.id)
        report.status, report.error, report.finished_at = "FAILED", "Broker not available", utc_now()
        db.commit()
        body = {"report_id": report.id, "detail": "Message broker not available, try again later"}
        return JSONResponse(status_code=503, content=body)
    return {"report_id": report.id, "status": report.status}


@router.get("/reports/{report_id}", response_model=ReportOut)
def get_report(report_id: int, db: Db):
    report = db.get(ReconciliationReport, report_id)
    if report is None:
        raise HTTPException(404, "Report not found")
    return report


@router.get("/daily-totals")
def get_real_daily_totals(day: dt.date, request: Request):
    """Count, amount and fees of the completed payments of one day, from the payments table."""
    records = request.app.state.payment_service.records_for_day(day)
    return daily_totals([
        {"date": day.isoformat(), "status": r.state.lower(), "amount": r.amount, "fee": r.fee}
        for r in records
    ])
