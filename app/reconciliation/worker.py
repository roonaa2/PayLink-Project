"""Run with: python -m app.reconciliation.worker

Takes one settlement file at a time from RabbitMQ, so a big file never slows the API.
"""
import logging
import os

import pika
from sqlalchemy.orm import sessionmaker

from app.database import engine

from .broker import QUEUE
from .models import ReconciliationReport, utc_now
from .runner import reconcile_settlement

log = logging.getLogger("reconciliation")


def process(report_id: int, sessions: sessionmaker, payments) -> None:
    """Reconcile one saved report. A report that is not PENDING is left alone (redelivery)."""
    with sessions() as db:
        report = db.get(ReconciliationReport, report_id)
        if report is None or report.status != "PENDING":
            log.info("report %s: nothing to do", report_id)
            return
        biller_code, day, settlement_csv = report.biller_code, report.settlement_date, report.settlement_csv
    result, error = None, None
    try:
        result = reconcile_settlement(payments, biller_code, day, settlement_csv)
    except ValueError as problem:
        error = str(problem)
    with sessions.begin() as db:
        report = db.get(ReconciliationReport, report_id)
        report.status, report.result, report.error = ("FAILED" if error else "DONE"), result, error
        report.finished_at = utc_now()
    log.info("report %s: %s", report_id, error or "done")


def main() -> None:
    from app.payments.integrations import RabbitPublisher, worker_payment_service

    logging.basicConfig(level=logging.INFO)
    url = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
    sessions = sessionmaker(engine, expire_on_commit=False)
    payments = worker_payment_service(sessions, RabbitPublisher(url))  # SMS for settled payments

    channel = pika.BlockingConnection(pika.URLParameters(url)).channel()
    channel.queue_declare(queue=QUEUE, durable=True)
    channel.basic_qos(prefetch_count=1)

    def on_message(ch, method, properties, body):
        try:
            process(int(body), sessions, payments)
        except Exception:  # A broken message must not stop the worker for every other file.
            log.exception("report %r could not be processed", body)
        ch.basic_ack(delivery_tag=method.delivery_tag)

    channel.basic_consume(queue=QUEUE, on_message_callback=on_message)
    log.info("waiting for settlement files")
    channel.start_consuming()


if __name__ == "__main__":
    main()
