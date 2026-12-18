"""Payment notifications (Observer pattern)."""
import time
from collections.abc import Callable
from dataclasses import dataclass

MAX_RETRIES = 3


@dataclass(frozen=True)
class PaymentEvent:
    payment_id: str  # the payment reference, e.g. "PL-F68EA2D8282A"
    phone: str
    status: str
    amount: str


class ChannelObserver:
    """Sends one kind of message (SMS or push) when a payment event happens."""

    def __init__(
        self,
        name: str,
        send: Callable[[str, str], None],
        delay: float = 0.0,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.name = name
        self.send = send
        self.delay = delay  # first wait between retries, doubled each time
        self.sleep = sleep

    def notify(self, event: PaymentEvent) -> str:
        message = f"Payment {event.payment_id} of {event.amount} EGP: {event.status}"
        for attempt in range(1 + MAX_RETRIES):
            try:
                self.send(event.phone, message)
                return "sent"
            except ConnectionError:
                if attempt < MAX_RETRIES and self.delay:
                    self.sleep(self.delay * 2**attempt)
        return "undelivered"


class PaymentEvents:
    """The subject: keeps the observers and tells them about each event."""

    def __init__(self):
        self.observers: list[ChannelObserver] = []

    def subscribe(self, observer: ChannelObserver) -> None:
        self.observers.append(observer)

    def publish(self, event: PaymentEvent) -> dict[str, str]:
        return {observer.name: observer.notify(event) for observer in self.observers}
