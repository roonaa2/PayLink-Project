import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.biller_catalog.router import router as catalog_router
from app.biller_integration.callbacks import CallbackStore, create_callback_router
from app.biller_integration.factory import build_biller_factory
from app.fees.router import router as fees_router
from app.notifications.router import router as notifications_router
from app.reconciliation.router import router as reconciliation_router


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    app_instance.state.biller_factory = build_biller_factory()
    yield
    await app_instance.state.biller_factory.close_all()


app = FastAPI(title="PayLink API", lifespan=lifespan)

callback_store = CallbackStore(os.getenv("CALLBACK_DB_PATH", "data/biller_callbacks.db"))
app.include_router(fees_router)
app.include_router(catalog_router)
app.include_router(create_callback_router(callback_store))
app.include_router(reconciliation_router)
app.include_router(notifications_router)


@app.get("/")
def home():
    return {"message": "PayLink API is running"}




@app.get("/health")
def health():
    return {"status": "ok"}
