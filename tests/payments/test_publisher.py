"""The broker can be down for a few seconds (e.g. a restart). Events must wait for it, not be lost."""
import pika
import pytest

from app.notifications import PaymentEvent
from app.payments import integrations
from app.payments.integrations import RabbitPublisher

EVENT = PaymentEvent("PL-1", "01000000000", "completed", "352.50")


class Broker:
    """Refuses the first `down` connections, then accepts and records what is published."""

    def __init__(self, monkeypatch, down):
        self.down = down
        self.published = []
        monkeypatch.setattr(integrations.pika, "BlockingConnection", self.connect)
        monkeypatch.setattr(integrations, "publish_event", lambda channel, event: self.published.append(event))

    def connect(self, parameters):
        if self.down > 0:
            self.down -= 1
            raise pika.exceptions.AMQPConnectionError("connection refused")
        return self

    def channel(self):
        return self

    def queue_declare(self, **options):
        pass


@pytest.fixture
def waits():
    return []


def publisher(waits):
    return RabbitPublisher("amqp://test", sleep=waits.append)


def test_event_waits_for_a_broker_that_is_starting(monkeypatch, waits):
    broker = Broker(monkeypatch, down=2)
    publisher(waits)._publish(EVENT)
    assert broker.published == [EVENT]
    assert waits == [1, 3]


def test_event_survives_a_slow_broker_restart(monkeypatch, waits):
    # Seen in Docker: RabbitMQ took more than 14 s to come back, and one SMS was lost.
    broker = Broker(monkeypatch, down=4)
    publisher(waits)._publish(EVENT)
    assert broker.published == [EVENT]
    assert sum(waits) >= 44


def test_event_is_given_up_after_the_last_wait_and_logged(monkeypatch, waits, caplog):
    broker = Broker(monkeypatch, down=99)
    publisher(waits)._publish(EVENT)
    assert broker.published == []
    assert waits == [1, 3, 10, 30, 60]
    assert "event PL-1 lost" in caplog.text
