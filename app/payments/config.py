"""Business numbers for payments. Change them with environment variables, not in the code."""
from pydantic_settings import BaseSettings

from app.biller_integration.retry_policy import UnknownPaymentRetryPolicy


class PaymentSettings(BaseSettings):
    biller_timeout_seconds: float = 10.0
    # When to ask about an Unknown payment, counted from the moment it became Unknown.
    payment_requery_seconds: tuple[int, ...] = UnknownPaymentRetryPolicy().delays_seconds
    # A payment still SENT_TO_BILLER after this long (lost callback, crash) becomes Unknown.
    payment_callback_wait_seconds: int = 300
    # How often the background job looks for work.
    payment_check_every_seconds: int = 5
