"""The notification log with real payment events, on PostgreSQL (SQLite does not check column types).

Payments identify themselves by their reference, e.g. "PL-F68EA2D8282A", which is text.
"""
import logging

from sqlalchemy import select

from app.notifications import PaymentEvent, worker
from app.notifications.log import save_results
from app.notifications.models import NotificationLog

EVENT = PaymentEvent(payment_id="PL-F68EA2D8282A", phone="01000000000", status="completed", amount="352.50")


def test_a_payment_reference_is_saved_in_the_log(session):
    save_results(session, EVENT, {"sms": "sent", "push": "sent"})

    query = select(NotificationLog.payment_id, NotificationLog.channel).order_by(NotificationLog.channel)
    assert session.execute(query).all() == [("PL-F68EA2D8282A", "push"), ("PL-F68EA2D8282A", "sms")]


def test_a_broken_log_does_not_stop_the_worker(monkeypatch, caplog):
    def broken_database():
        raise RuntimeError("database is down")

    monkeypatch.setattr(worker, "SessionLocal", broken_database)
    with caplog.at_level(logging.ERROR, logger="notifications"):
        worker.store_result(EVENT, {"sms": "sent"})  # must not raise
    assert "PL-F68EA2D8282A" in caplog.text
