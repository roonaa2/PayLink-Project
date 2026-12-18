from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db

from .models import NotificationLog

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
def notification_status(payment_id: int, db: Annotated[Session, Depends(get_db)]):
    query = (
        select(NotificationLog)
        .where(NotificationLog.payment_id == payment_id)
        .order_by(NotificationLog.id)
    )
    return [
        {"payment_id": row.payment_id, "channel": row.channel, "status": row.status}
        for row in db.scalars(query)
    ]
