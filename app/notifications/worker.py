"""Run with: python -m app.notifications.worker"""
import logging
import os

import pika

from app.database import SessionLocal

from .broker import QUEUE, handle_message
from .log import save_results
from .service import ChannelObserver, PaymentEvents

log = logging.getLogger("notifications")
RETRY_DELAY = 1.0


def mock_send(channel_name):
    def send(phone, message):
        log.info("%s to %s: %s", channel_name, phone, message)

    return send


def store_result(event, results):
    try:
        with SessionLocal() as db:
            save_results(db, event, results)
    except Exception:  # The messages were already sent; only the record of them is missing.
        log.exception("could not save the notification log for %s", event.payment_id)


def main():
    logging.basicConfig(level=logging.INFO)
    events = PaymentEvents()
    for name in ("sms", "push"):
        events.subscribe(ChannelObserver(name, mock_send(name), delay=RETRY_DELAY))

    url = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
    channel = pika.BlockingConnection(pika.URLParameters(url)).channel()
    channel.queue_declare(queue=QUEUE, durable=True)

    def on_message(ch, method, properties, body):
        log.info("result: %s", handle_message(body, events, store_result))
        ch.basic_ack(delivery_tag=method.delivery_tag)

    channel.basic_consume(queue=QUEUE, on_message_callback=on_message)
    log.info("waiting for payment events")
    channel.start_consuming()


if __name__ == "__main__":
    main()
