import asyncio
import hashlib
import hmac
import json
import logging
import os
import time
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation

import httpx
from fastapi import Body, FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

app = FastAPI(title="PayLink Mock Billers", version="2.0")
SECRET = os.getenv("ELECTROCO_SECRET", "local-dev-secret")
CALLBACKS: dict[str, dict] = {}
ELECTROCO_PAYMENTS: dict[str, dict] = {}
AQUACO_PAYMENTS: dict[str, dict] = {}


def _sign_payload(payload: dict, secret: str) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@app.get("/health")
def health():
    return {"status": "ok"}


def verify_signature(payload: dict, signature: str | None) -> None:
    secret = os.getenv("ELECTROCO_SECRET", SECRET)
    expected = _sign_payload(payload, secret)
    if not signature or not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=401, detail="Invalid signature")


@app.post("/electroco/v2/inquiry")
def electroco_inquiry(payload: dict, x_signature: str | None = Header(default=None)):
    verify_signature(payload, x_signature)
    meter = payload.get("meter_id")
    if not meter:
        raise HTTPException(status_code=400, detail="meter_id required")
    delay = float(os.getenv("ELECTROCO_DELAY_SECONDS", "0"))
    if delay > 0:
        # Sync route intentionally executes in FastAPI's worker thread.
        time.sleep(delay)
    return {"account_id": meter, "due_piasters": 35000}


@app.post("/electroco/v2/payments")
def electroco_payment(payload: dict, x_signature: str | None = Header(default=None)):
    verify_signature(payload, x_signature)
    ref = payload.get("client_reference")
    if not ref or payload.get("amount_piasters", 0) <= 0:
        raise HTTPException(status_code=422, detail="Invalid payment request")
    delay = float(os.getenv("ELECTROCO_DELAY_SECONDS", "0"))
    if delay > 0:
        time.sleep(delay)
    record = {
        "transaction_id": "EC-" + ref,
        "result": "paid",
        "message": "Payment completed",
    }
    ELECTROCO_PAYMENTS[ref] = record
    return record


@app.post("/electroco/v2/payments/status")
def electroco_payment_status(payload: dict, x_signature: str | None = Header(default=None)):
    verify_signature(payload, x_signature)
    ref = payload.get("client_reference")
    if not ref:
        raise HTTPException(status_code=400, detail="client_reference required")
    record = ELECTROCO_PAYMENTS.get(ref)
    if not record:
        return {
            "transaction_id": "EC-" + ref,
            "result": "rejected",
            "message": "Payment not found",
        }
    return record


@app.post("/aquaco/soap/inquiry")
async def aquaco_inquiry(body: str = Body(..., media_type="text/xml")):
    root = ET.fromstring(body)
    account = root.findtext("WaterAccount")
    if not account:
        raise HTTPException(status_code=400, detail="WaterAccount required")
    await asyncio.sleep(float(os.getenv("AQUACO_DELAY_SECONDS", "2")))
    response = ET.Element("InquiryResponse")
    ET.SubElement(response, "ResultCode").text = "00"
    ET.SubElement(response, "WaterAccount").text = account
    ET.SubElement(response, "OutstandingAmount").text = "120.00"
    return Response(ET.tostring(response, encoding="unicode"), media_type="text/xml")


@app.post("/aquaco/soap/payment")
async def aquaco_payment(body: str = Body(..., media_type="text/xml")):
    root = ET.fromstring(body)
    account = root.findtext("WaterAccount")
    paylink_ref = root.findtext("PayLinkReference") or "UNKNOWN"
    try:
        amount = Decimal(root.findtext("PaidAmount") or "0")
    except InvalidOperation as exc:
        raise HTTPException(status_code=400, detail="Invalid PaidAmount") from exc
    await asyncio.sleep(float(os.getenv("AQUACO_DELAY_SECONDS", "2")))
    response = ET.Element("PaymentResponse")
    if amount <= 0:
        ET.SubElement(response, "ResultCode").text = "A18"
        ET.SubElement(response, "Description").text = "Payment amount must be positive"
        AQUACO_PAYMENTS[paylink_ref] = {
            "code": "A18",
            "description": "Payment amount must be positive",
            "receipt": "",
        }
    elif amount > Decimal("120.00"):
        ET.SubElement(response, "ResultCode").text = "A17"
        ET.SubElement(response, "Description").text = "Payment exceeds outstanding bill"
        AQUACO_PAYMENTS[paylink_ref] = {
            "code": "A17",
            "description": "Payment exceeds outstanding bill",
            "receipt": "",
        }
    else:
        receipt = "AQ-" + (account or "UNKNOWN")
        ET.SubElement(response, "ResultCode").text = "00"
        ET.SubElement(response, "Description").text = "Payment completed"
        ET.SubElement(response, "ReceiptNumber").text = receipt
        AQUACO_PAYMENTS[paylink_ref] = {
            "code": "00",
            "description": "Payment completed",
            "receipt": receipt,
        }
    return Response(ET.tostring(response, encoding="unicode"), media_type="text/xml")


@app.post("/aquaco/soap/status")
async def aquaco_status(body: str = Body(..., media_type="text/xml")):
    root = ET.fromstring(body)
    paylink_ref = root.findtext("PayLinkReference")
    if not paylink_ref:
        raise HTTPException(status_code=400, detail="PayLinkReference required")
    record = AQUACO_PAYMENTS.get(paylink_ref)
    response = ET.Element("StatusResponse")
    if not record:
        ET.SubElement(response, "ResultCode").text = "A04"
        ET.SubElement(response, "Description").text = "Payment not found"
    else:
        ET.SubElement(response, "ResultCode").text = record["code"]
        ET.SubElement(response, "Description").text = record["description"]
        if record["receipt"]:
            ET.SubElement(response, "ReceiptNumber").text = record["receipt"]
    return Response(ET.tostring(response, encoding="unicode"), media_type="text/xml")


class TopUpRequest(BaseModel):
    phone_number: str = Field(min_length=5)
    amount: Decimal = Field(gt=0)
    client_reference: str = Field(min_length=1)
    callback_url: str = Field(min_length=1)


async def _deliver_topupnet_callback(
    payment_reference: str,
    status: str,
    duplicate: bool = False,
) -> None:
    payload = CALLBACKS.get(payment_reference)
    if not payload:
        return
    callback = {
        "event_id": "EVENT-" + payment_reference,
        "client_reference": payment_reference,
        "status": status,
    }
    async with httpx.AsyncClient(timeout=10) as client:
        for _ in range(2 if duplicate else 1):
            response = await client.post(payload["callback_url"], json=callback)
            response.raise_for_status()
    payload["final_status"] = status


@app.post("/topupnet/topups")
async def topupnet_submit(payload: TopUpRequest):
    record = payload.model_dump(mode="json")
    record["request_id"] = "TN-" + payload.client_reference
    record["final_status"] = "accepted"
    CALLBACKS[payload.client_reference] = record
    if os.getenv("TOPUPNET_AUTO_CALLBACK", "true").lower() == "true":
        delay = float(os.getenv("TOPUPNET_CALLBACK_DELAY_SECONDS", "120"))
        status = os.getenv("TOPUPNET_FINAL_STATUS", "success").lower()
        if status not in {"success", "failed"}:
            status = "success"
        asyncio.create_task(_delayed_callback(payload.client_reference, status, delay))
    return {"request_id": record["request_id"], "status": "accepted"}


@app.get("/topupnet/topups/{payment_reference}")
async def topupnet_status(payment_reference: str):
    payload = CALLBACKS.get(payment_reference)
    if not payload:
        raise HTTPException(status_code=404, detail="Unknown payment reference")
    return {
        "request_id": payload["request_id"],
        "client_reference": payment_reference,
        "status": payload["final_status"],
    }


async def _delayed_callback(payment_reference: str, status: str, delay: float) -> None:
    await asyncio.sleep(delay)
    try:
        await _deliver_topupnet_callback(payment_reference, status)
    except Exception:
        logger.exception("Mock TopUpNet callback delivery failed")


@app.post("/topupnet/test-callback/{payment_reference}/{status}")
async def trigger_topupnet_callback(
    payment_reference: str,
    status: str,
    duplicate: bool = False,
):
    payload = CALLBACKS.get(payment_reference)
    if not payload:
        raise HTTPException(status_code=404, detail="Unknown payment reference")
    if status not in {"success", "failed"}:
        raise HTTPException(status_code=400, detail="status must be success or failed")
    callback = {
        "event_id": "EVENT-" + payment_reference,
        "client_reference": payment_reference,
        "status": status,
    }
    await _deliver_topupnet_callback(payment_reference, status, duplicate)
    return {"sent": 2 if duplicate else 1, "callback": callback}
