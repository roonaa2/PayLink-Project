"""Business errors of Payment Processing. router.py turns each one into an HTTP status."""


class PaymentError(Exception):
    """Base class, so one handler can catch them all."""


class BillerNotFound(PaymentError):
    """The biller is not in the catalog, is disabled, or has no integration."""


class BillNotFound(PaymentError):
    """The biller does not know this meter, account or phone number."""


class BillerNotAnswering(PaymentError):
    """The biller is down or too slow to tell us the bill."""


class AmountNeeded(PaymentError):
    """This biller has no bill to look up, so the customer must give an amount."""


class IdempotencyConflict(PaymentError):
    """The idempotency key was already used for a different request."""


class PaymentNotFound(PaymentError):
    """No payment has this reference."""


class RefundNotAllowed(PaymentError):
    """The payment is not completed, or its refund was already requested or decided."""
