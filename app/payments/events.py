"""Tell the customer about a payment, through the Notifications module."""
import logging
from collections.abc import Callable

from app.notifications import PaymentEvent

from .models import Payment

log = logging.getLogger("payments")

Notify = Callable[[PaymentEvent], None]


def tell_customer(notify: Notify, payment: Payment, phone: str, status: str) -> None:
    """Call this after the commit: a broken broker must never break a finished payment."""
    try:
        notify(PaymentEvent(payment.reference, phone, status, str(payment.total)))
    except Exception:
        log.exception("could not publish the event for %s", payment.reference)
