from fastapi import FastAPI

from app.biller_catalog.router import router as catalog_router
from app.fees.router import router as fees_router

app = FastAPI()
app.include_router(fees_router)
app.include_router(catalog_router)


@app.get("/")
def home():
    return {"message": "PayLink API is running"}