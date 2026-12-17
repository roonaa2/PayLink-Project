"""Refund of a completed payment: the customer asks, support decides (FR-27).

The payment itself stays COMPLETED, because the brief makes that state final. The request has
its own small life: PENDING, then APPROVED or REJECTED.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .errors import PaymentNotFound, RefundNotAllowed
from .events import Notify, tell_customer
from .models import Payment, RefundRequest, utc_now
from .ports import ConnectModules
from .states import PaymentState


class RefundService:
    def __init__(self, sessions: sessionmaker[Session], connect: ConnectModules, notify: Notify):
        self.sessions = sessions
        self.connect = connect
        self.notify = notify

    def request(self, reference: str, reason: str) -> RefundRequest:
        """Record the request. No money moves yet."""
        with self.sessions.begin() as db:
            payment = self._locked_payment(db, reference)
            if payment.state != PaymentState.COMPLETED:
                raise RefundNotAllowed(f"payment is {payment.state}, not COMPLETED")
            if self._request_for(db, payment) is not None:
                raise RefundNotAllowed("a refund was already requested for this payment")
            refund = RefundRequest(payment_id=payment.id, reason=reason, status="PENDING")
            db.add(refund)
            return refund

    def decide(self, reference: str, approve: bool, reason: str) -> RefundRequest:
        with self.sessions.begin() as db:
            payment = self._locked_payment(db, reference)
            refund = self._request_for(db, payment)
            if refund is None or refund.status != "PENDING":
                raise RefundNotAllowed("there is no pending refund request for this payment")
            refund.status = "APPROVED" if approve else "REJECTED"
            refund.decision_reason = reason
            refund.decided_at = utc_now()
            modules = self.connect(db)
            if approve:
                modules.wallet.refund(payment.customer_id, payment.amount, payment.id)
            phone = modules.accounts.phone_of(payment.customer_id)
        status = f"refund {refund.status.lower()}. Reason: {reason}"
        tell_customer(self.notify, payment, phone, status)
        return refund

    def _locked_payment(self, db: Session, reference: str) -> Payment:
        """The row lock stops two clicks on "approve" from paying the refund twice."""
        query = select(Payment).where(Payment.reference == reference).with_for_update()
        payment = db.scalar(query)
        if payment is None:
            raise PaymentNotFound(reference)
        return payment

    def _request_for(self, db: Session, payment: Payment) -> RefundRequest | None:
        return db.scalar(select(RefundRequest).where(RefundRequest.payment_id == payment.id))
