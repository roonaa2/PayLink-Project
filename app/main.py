from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.accounts_wallet.exceptions import (
    AccountBlocked,
    InsufficientFunds,
    LimitExceeded,
)
from app.accounts_wallet.router import router as accounts_wallet_router

app = FastAPI()
app.include_router(accounts_wallet_router)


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