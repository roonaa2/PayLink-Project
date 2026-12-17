"""Payment notifications (Observer pattern)."""
from collections.abc import Callable
from dataclasses import dataclass

MAX_RETRIES = 3


@dataclass(frozen=True)
class PaymentEvent:
    payment_id: int
    phone: str
    status: str
    amount: str


class ChannelObserver:
    """Sends one kind of message (SMS or push) when a payment event happens."""

    def __init__(self, name: str, send: Callable[[str, str], None]):
        self.name = name
        self.send = send

    def notify(self, event: PaymentEvent) -> str:
        message = f"Payment {event.payment_id} of {event.amount} EGP: {event.status}"
        for _ in range(1 + MAX_RETRIES):
            try:
                self.send(event.phone, message)
                return "sent"
            except ConnectionError:
                continue
        return "undelivered"


class PaymentEvents:
    """The subject: keeps the observers and tells them about each event."""

    def __init__(self):
        self.observers: list[ChannelObserver] = []

    def subscribe(self, observer: ChannelObserver) -> None:
        self.observers.append(observer)

    def publish(self, event: PaymentEvent) -> dict[str, str]:
        return {observer.name: observer.notify(event) for observer in self.observers}