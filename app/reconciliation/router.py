from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .service import daily_totals, reconcile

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
