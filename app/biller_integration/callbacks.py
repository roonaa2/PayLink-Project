import logging
import sqlite3
from collections.abc import Awaitable, Callable
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

logger = logging.getLogger(__name__)


class CallbackStore:
    """Small SQLite inbox for local use; use a shared DB in multi-instance deployment."""

    def __init__(self, database_path: str = "data/biller_callbacks.db"):
        self.database_path = database_path
        self._memory_conn: sqlite3.Connection | None = None
        if database_path == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
        else:
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS callbacks (
                    event_id TEXT PRIMARY KEY,
                    payment_reference TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL
                )"""
            )

    @contextmanager
    def _db(self):
        if self._memory_conn is not None:
            db = self._memory_conn
            try:
                yield db
                db.commit()
            except Exception:
                db.rollback()
                raise
            return

        db = sqlite3.connect(self.database_path, timeout=10)
        try:
            db.execute("PRAGMA busy_timeout = 10000")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def reserve_once(self, event_id: str, payment_reference: str, status: str) -> bool:
        with self._db() as db:
            result = db.execute(
                "INSERT OR IGNORE INTO callbacks VALUES (?, ?, ?)",
                (event_id, payment_reference, status),
            )
            return result.rowcount == 1

    def release_for_retry(self, event_id: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM callbacks WHERE event_id = ?", (event_id,))


async def _default_callback_handler(
    *,
    payment_reference: str,
    status: str,
    provider_event_id: str,
) -> None:
    logger.info(
        "Recorded TopUpNet callback %s for %s with status %s",
        provider_event_id,
        payment_reference,
        status,
    )


def create_callback_router(
    store: CallbackStore,
    payment_callback_handler: Callable[..., Awaitable[None]] | None = None,
) -> APIRouter:
    """Deduplicates callbacks; Payment Processing owns payment status changes."""
    router = APIRouter(tags=["Biller Callbacks"])

    @router.post("/callbacks/topupnet")
    async def topupnet_callback(request: Request):
        try:
            data = await request.json()
        except Exception as exc:
            raise HTTPException(400, "Invalid JSON callback") from exc

        if not isinstance(data, dict):
            raise HTTPException(400, "Callback must be a JSON object")

        event_id = str(data.get("event_id", "")).strip()
        payment_ref = str(data.get("client_reference", "")).strip()
        status = str(data.get("status", "")).lower()
        if not event_id or not payment_ref or status not in {"success", "failed"}:
            raise HTTPException(400, "Invalid TopUpNet callback fields")

        if not store.reserve_once(event_id, payment_ref, status):
            logger.warning("Duplicate TopUpNet callback ignored: %s", event_id)
            return {"received": True, "duplicate": True}

        handler = (
            payment_callback_handler
            or getattr(request.app.state, "biller_callback_handler", None)
            or _default_callback_handler
        )
        try:
            await handler(
                payment_reference=payment_ref,
                status=status,
                provider_event_id=event_id,
            )
        except Exception as exc:
            store.release_for_retry(event_id)
            logger.exception("TopUpNet callback processing failed: %s", event_id)
            raise HTTPException(503, "Callback processing failed; retry later") from exc

        return {"received": True, "duplicate": False}

    return router
