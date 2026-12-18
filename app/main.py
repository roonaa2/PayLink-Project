import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.accounts_wallet.exceptions import (
    AccountBlocked,
    InsufficientFunds,
    LimitExceeded,
)
from app.accounts_wallet.router import router as accounts_wallet_router
from app.biller_catalog.router import router as catalog_router
from app.biller_integration.callbacks import CallbackStore, create_callback_router
from app.biller_integration.factory import build_biller_factory
from app.fees.router import router as fees_router
from app.notifications.router import router as notifications_router
from app.payments.errors import PaymentError
from app.payments.integrations import payments_running
from app.payments.router import payment_error_handler
from app.payments.router import router as payments_router
from app.reconciliation.router import router as reconciliation_router
from app.ui import router as ui_router


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    app_instance.state.biller_factory = build_biller_factory()
    async with payments_running(app_instance):
        yield
    await app_instance.state.biller_factory.close_all()


app = FastAPI(title="PayLink API", lifespan=lifespan)

callback_store = CallbackStore(
    os.getenv("CALLBACK_DB_PATH", "data/biller_callbacks.db")
)
app.include_router(accounts_wallet_router)
app.include_router(fees_router)
app.include_router(catalog_router)
app.include_router(create_callback_router(callback_store))
app.include_router(payments_router)
app.include_router(ui_router)
app.add_exception_handler(PaymentError, payment_error_handler)
app.include_router(reconciliation_router)
app.include_router(notifications_router)


@app.exception_handler(InsufficientFunds)
async def insufficient_funds_handler(
    request: Request,
    exc: InsufficientFunds,
) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(AccountBlocked)
async def account_blocked_handler(
    request: Request,
    exc: AccountBlocked,
) -> JSONResponse:
    return JSONResponse(status_code=403, content={"detail": str(exc)})


@app.exception_handler(LimitExceeded)
async def limit_exceeded_handler(
    request: Request,
    exc: LimitExceeded,
) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": exc.reason})


@app.get("/")
def home():
    return {"message": "PayLink API is running"}


@app.get("/health")
def health():
    return {"status": "ok"}
