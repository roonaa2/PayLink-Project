"""REST endpoints of Payment Processing."""
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import errors
from .refunds import RefundService
from .service import PaymentRequest, PaymentService
from .states import PaymentState

router = APIRouter(prefix="/payments", tags=["Payments"])

HTTP_STATUS = {
    errors.BillerNotFound: (404, "biller not found"),
    errors.BillNotFound: (404, "bill not found"),
    errors.PaymentNotFound: (404, "payment not found"),
    errors.IdempotencyConflict: (409, "this Idempotency-Key was used for a different payment"),
    errors.RefundNotAllowed: (409, "refund not allowed"),
    errors.AmountNeeded: (422, "this biller has no bill, so an amount is needed"),
    errors.BillerNotAnswering: (503, "biller unavailable"),
}

MESSAGES = {
    PaymentState.COMPLETED: "Payment completed",
    PaymentState.REFUNDED: "Payment failed. Your money is back in your wallet",
    PaymentState.REJECTED: "Payment rejected. No money was taken",
}


async def payment_error_handler(request: Request, error: errors.PaymentError) -> JSONResponse:
    status, message = HTTP_STATUS[type(error)]
    return JSONResponse({"detail": message, "reason": str(error)}, status_code=status)


def payment_service(request: Request) -> PaymentService:
    return request.app.state.payment_service


def refund_service(request: Request) -> RefundService:
    return request.app.state.refund_service


Payments = Annotated[PaymentService, Depends(payment_service)]
Refunds = Annotated[RefundService, Depends(refund_service)]
Amount = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Reason = Annotated[str, Field(min_length=3, max_length=255)]


class InquiryIn(BaseModel):
    biller_code: str
    account_ref: str = Field(min_length=1, max_length=100)
    amount: Amount | None = None


class PaymentIn(BaseModel):
    customer_id: uuid.UUID
    agent_id: uuid.UUID | None = None  # when paying at an agent's shop
    biller_code: str
    account_ref: str = Field(min_length=1, max_length=100)
    amount: Amount


class RefundIn(BaseModel):
    reason: Reason


class RefundDecisionIn(BaseModel):
    approve: bool
    reason: Reason


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class QuoteOut(Out):
    biller_code: str
    account_ref: str
    amount: Decimal
    fee: Decimal
    total: Decimal


class StateChangeOut(Out):
    from_state: str | None
    to_state: str
    reason: str
    changed_at: datetime


class PaymentOut(Out):
    reference: str
    customer_id: uuid.UUID
    agent_id: uuid.UUID | None
    biller_code: str
    account_ref: str
    amount: Decimal
    fee: Decimal
    total: Decimal
    state: PaymentState
    created_at: datetime
    history: list[StateChangeOut]


class PayOut(BaseModel):
    message: str
    payment: PaymentOut


class RefundOut(Out):
    status: str
    reason: str
    decision_reason: str | None


# TODO: these endpoints need the login and role checks from the Accounts module. Until then
# customer_id comes from the request body, and anyone can search or decide a refund.
@router.post("/inquiry")
async def inquire(body: InquiryIn, payments: Payments) -> QuoteOut:
    """Amount, fee and total, before paying. Creates no payment."""
    return await payments.inquire(body.biller_code, body.account_ref, body.amount)


@router.post("")
async def pay(
    body: PaymentIn,
    payments: Payments,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=64)],
) -> PayOut:
    """Pay a bill. Sending the same Idempotency-Key again returns the original payment."""
    request = PaymentRequest(**body.model_dump(), idempotency_key=idempotency_key)
    payment = await payments.pay(request)
    message = MESSAGES.get(payment.state, "Your payment is being processed")
    return PayOut(message=message, payment=PaymentOut.model_validate(payment))


@router.get("")
def search(
    payments: Payments,
    reference: str | None = None,
    customer_id: uuid.UUID | None = None,
    state: PaymentState | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[PaymentOut]:
    """For support: newest first. A reference may be just its first characters."""
    return payments.search(reference, customer_id, state, limit)


@router.get("/{reference}")
def get_payment(reference: str, payments: Payments) -> PaymentOut:
    """One payment with its full history."""
    return payments.get(reference)


@router.post("/{reference}/refund-request", status_code=201)
def request_refund(reference: str, body: RefundIn, refunds: Refunds) -> RefundOut:
    return refunds.request(reference, body.reason)


@router.post("/{reference}/refund-decision")
def decide_refund(reference: str, body: RefundDecisionIn, refunds: Refunds) -> RefundOut:
    return refunds.decide(reference, body.approve, body.reason)
