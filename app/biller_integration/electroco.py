import asyncio
import hashlib
import hmac
import json
from decimal import ROUND_HALF_UP, Decimal

import httpx

from .base import BillerAdapter
from .errors import BillerProtocolError, BillerRejected, BillerTimeout, BillerUnavailable
from .models import InquiryResult, PaymentResult, PaymentStatus


def egp_to_piasters(amount: Decimal) -> int:
    if not isinstance(amount, Decimal):
        raise TypeError("amount must be Decimal")
    if not amount.is_finite() or amount < 0:
        raise ValueError("amount must be finite and non-negative")
    return int((amount * Decimal(100)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def piasters_to_egp(amount: int) -> Decimal:
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
        raise ValueError("due_piasters must be a non-negative integer")
    return (Decimal(amount) / Decimal(100)).quantize(Decimal("0.01"))


def sign_payload(payload: dict, secret: str) -> str:
    """Team-defined v2 signing rule: HMAC-SHA256 of canonical compact JSON."""
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class ElectroCoAdapter(BillerAdapter):
    """ElectroCo v2. Field names/signing format are our documented mock contract."""

    def __init__(
        self,
        base_url: str,
        secret: str,
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.secret = secret
        self.timeout = timeout
        self._client = client
        self._owns_client = client is None

   
    async def _post(self, path: str, payload: dict) -> dict:
        try:
            if self._client is None:
                self._client = httpx.AsyncClient(timeout=self.timeout)

            async with asyncio.timeout(self.timeout):
                response = await self._client.post(
                    f"{self.base_url}{path}",
                    json=payload,
                    headers={"X-Signature": sign_payload(payload, self.secret)},
                )

            if response.status_code in (400, 409, 422):
                raise BillerRejected(response.text or "ElectroCo rejected request")

            response.raise_for_status()
            data = response.json()

            if not isinstance(data, dict):
                raise BillerProtocolError(
                    "ElectroCo response must be a JSON object"
                )

            return data

        except (httpx.TimeoutException, TimeoutError) as exc:
            raise BillerTimeout("ElectroCo response timed out") from exc

        except httpx.HTTPStatusError as exc:
            raise BillerUnavailable(
                f"ElectroCo HTTP error {exc.response.status_code}"
            ) from exc

        except httpx.RequestError as exc:
            raise BillerUnavailable("ElectroCo is unavailable") from exc

        except ValueError as exc:
            if isinstance(exc, BillerProtocolError):
                raise
            raise BillerProtocolError(
                "ElectroCo returned invalid JSON"
            ) from exc


    async def inquire(self, customer_reference: str) -> InquiryResult:
        data = await self._post("/v2/inquiry", {"meter_id": customer_reference})
        try:
            account = str(data["account_id"])
            amount = piasters_to_egp(data["due_piasters"])
            if not account:
                raise ValueError("empty account")
            return InquiryResult("ElectroCo", account, amount, details="Electricity bill")
        except (KeyError, TypeError, ValueError) as exc:
            raise BillerProtocolError("Invalid ElectroCo inquiry response") from exc

    async def pay(
        self,
        customer_reference: str,
        amount: Decimal,
        payment_reference: str,
    ) -> PaymentResult:
        if not isinstance(amount, Decimal) or not amount.is_finite() or amount <= 0:
            raise ValueError("amount must be a positive Decimal")
        payload = {
            "account_id": customer_reference,
            "amount_piasters": egp_to_piasters(amount),
            "client_reference": payment_reference,
        }
        data = await self._post("/v2/payments", payload)
        return self._parse_payment_response(data)

    async def query_payment_status(self, payment_reference: str) -> PaymentResult:
        data = await self._post(
            "/v2/payments/status",
            {"client_reference": payment_reference},
        )
        return self._parse_payment_response(data)

    @staticmethod
    def _parse_payment_response(data: dict) -> PaymentResult:
        try:
            result = data["result"]
            if result not in {"paid", "rejected", "unknown"}:
                raise ValueError("unknown result")
            status_map = {
                "paid": PaymentStatus.COMPLETED,
                "rejected": PaymentStatus.FAILED,
                "unknown": PaymentStatus.UNKNOWN,
            }
            return PaymentResult(
                "ElectroCo",
                str(data["transaction_id"]),
                status_map[result],
                str(data.get("message", result)),
                data,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise BillerProtocolError("Invalid ElectroCo payment response") from exc

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None
