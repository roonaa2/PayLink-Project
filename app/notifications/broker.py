"""Send payment events through RabbitMQ."""
import json
from dataclasses import asdict

from .service import PaymentEvent, PaymentEvents

QUEUE = "payment-events"


def publish_event(channel, event: PaymentEvent) -> None:
    channel.basic_publish(exchange="", routing_key=QUEUE, body=json.dumps(asdict(event)))


def handle_message(body: str | bytes, events: PaymentEvents) -> dict[str, str]:
    return events.publish(PaymentEvent(**json.loads(body)))