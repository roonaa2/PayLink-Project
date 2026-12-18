from app.notifications import ChannelObserver, PaymentEvent, PaymentEvents

EVENT = PaymentEvent(payment_id="PL-1", phone="01000000000", status="completed", amount="350.00")


class FakeProvider:
    def __init__(self, failures=0):
        self.failures = failures
        self.messages = []
        self.attempts = 0

    def send(self, phone, message):
        self.attempts += 1
        if self.attempts <= self.failures:
            raise ConnectionError("provider is down")
        self.messages.append(message)


def publish(**providers):
    events = PaymentEvents()
    for name, provider in providers.items():
        events.subscribe(ChannelObserver(name, provider.send))
    return events.publish(EVENT)


def test_customer_gets_sms_and_push():
    sms, push = FakeProvider(), FakeProvider()
    assert publish(sms=sms, push=push) == {"sms": "sent", "push": "sent"}
    assert "350.00" in sms.messages[0]


def test_temporary_failure_is_retried():
    sms = FakeProvider(failures=2)
    assert publish(sms=sms) == {"sms": "sent"}
    assert sms.attempts == 3


def test_provider_down_is_marked_undelivered():
    # Hard case 5: one attempt and 3 retries, and no error reaches the payment.
    sms, push = FakeProvider(failures=99), FakeProvider()
    assert publish(sms=sms, push=push) == {"sms": "undelivered", "push": "sent"}
    assert sms.attempts == 4


def test_retries_wait_longer_each_time():
    waits = []
    provider = FakeProvider(failures=99)
    observer = ChannelObserver("sms", provider.send, delay=1.0, sleep=waits.append)
    assert observer.notify(EVENT) == "undelivered"
    assert waits == [1.0, 2.0, 4.0]
