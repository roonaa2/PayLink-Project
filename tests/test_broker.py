from app.notifications import ChannelObserver, PaymentEvent, PaymentEvents
from app.notifications.broker import QUEUE, handle_message, publish_event

EVENT = PaymentEvent(payment_id="PL-1", phone="01000000000", status="completed", amount="350.00")


class FakeChannel:
    def __init__(self):
        self.sent = []

    def basic_publish(self, exchange, routing_key, body):
        self.sent.append((routing_key, body))


def test_event_goes_through_the_queue_to_the_observers():
    channel = FakeChannel()
    publish_event(channel, EVENT)
    queue, body = channel.sent[0]

    messages = []
    events = PaymentEvents()
    events.subscribe(ChannelObserver("sms", lambda phone, text: messages.append(phone)))

    assert queue == QUEUE
    assert handle_message(body, events) == {"sms": "sent"}
    assert messages == ["01000000000"]