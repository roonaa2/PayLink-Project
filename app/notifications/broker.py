"""Send payment events through RabbitMQ."""
import json
from collections.abc import Callable
from dataclasses import asdict

from .service import PaymentEvent, PaymentEvents

QUEUE = "payment-events"


def publish_event(channel, event: PaymentEvent) -> None:
    channel.basic_publish(exchange="", routing_key=QUEUE, body=json.dumps(asdict(event)))


def handle_message(
    body: str | bytes,
    events: PaymentEvents,
    on_result: Callable[[PaymentEvent, dict[str, str]], None] | None = None,
) -> dict[str, str]:
    event = PaymentEvent(**json.loads(body))
    results = events.publish(event)
    if on_result:
        on_result(event, results)
    return results
