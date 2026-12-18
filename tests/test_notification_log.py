import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.notifications import ChannelObserver, PaymentEvent, PaymentEvents
from app.notifications.broker import handle_message
from app.notifications.log import save_results
from app.notifications.models import NotificationLog

EVENT = PaymentEvent(payment_id="PL-7", phone="01000000000", status="completed", amount="350.00")


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


def test_final_status_of_each_channel_is_saved(session_factory):
    with session_factory() as db:
        save_results(db, EVENT, {"sms": "undelivered", "push": "sent"})
        rows = db.scalars(select(NotificationLog).order_by(NotificationLog.channel)).all()
    assert [(r.payment_id, r.channel, r.status) for r in rows] == [
        ("PL-7", "push", "sent"),
        ("PL-7", "sms", "undelivered"),
    ]


def test_worker_message_is_saved_through_the_callback(session_factory):
    events = PaymentEvents()
    events.subscribe(ChannelObserver("sms", lambda phone, text: None))
    body = '{"payment_id": "PL-7", "phone": "0100", "status": "completed", "amount": "350.00"}'

    def on_result(event, results):
        with session_factory() as db:
            save_results(db, event, results)

    handle_message(body, events, on_result)
    with session_factory() as db:
        assert db.scalars(select(NotificationLog.status)).all() == ["sent"]


def test_support_can_see_notification_status_of_a_payment(session_factory):
    with session_factory() as db:
        save_results(db, EVENT, {"sms": "undelivered"})

    def test_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    try:
        response = TestClient(app).get("/notifications?payment_id=PL-7")
    finally:
        app.dependency_overrides.clear()
    assert response.json() == [{"payment_id": "PL-7", "channel": "sms", "status": "undelivered"}]
