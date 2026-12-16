from fastapi import FastAPI

from app.fees.router import router as fees_router

app = FastAPI()
app.include_router(fees_router)


@app.get("/")
def home():
    return {"message": "PayLink API is running"}