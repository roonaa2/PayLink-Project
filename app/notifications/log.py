from sqlalchemy.orm import Session

from .models import NotificationLog
from .service import PaymentEvent


def save_results(db: Session, event: PaymentEvent, results: dict[str, str]) -> None:
    for channel, status in results.items():
        db.add(NotificationLog(payment_id=event.payment_id, channel=channel, status=status))
    db.commit()
