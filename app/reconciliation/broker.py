"""Settlement files go to the reconciliation worker through RabbitMQ."""
import os

import pika

QUEUE = "settlements"


def publish_settlement(report_id: int) -> None:
    """Raises if the broker does not answer; the caller tells the user to try again."""
    url = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
    connection = pika.BlockingConnection(pika.URLParameters(url))
    try:
        channel = connection.channel()
        channel.queue_declare(queue=QUEUE, durable=True)
        persistent = pika.BasicProperties(delivery_mode=pika.DeliveryMode.Persistent)
        channel.basic_publish("", QUEUE, str(report_id).encode(), properties=persistent)
    finally:
        connection.close()
