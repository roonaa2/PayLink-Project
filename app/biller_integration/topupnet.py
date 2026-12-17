from decimal import Decimal

import httpx

from .base import BillerAdapter
from .errors import BillerProtocolError, BillerRejected, BillerTimeout, BillerUnavailable
from .models import InquiryResult, PaymentResult, PaymentStatus


class TopUpNetAdapter(BillerAdapter):
    """TopUpNet accepts synchronously; final status arrives via callback."""

    def __init__(
        self,
        base_url: str,
        callback_url: str,
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.callback_url = callback_url
        self.timeout = timeout
        self._client = client
        self._owns_client = client is None

    async def inquire(self, customer_reference: str) -> InquiryResult:
        # Prepaid top-up has no outstanding bill inquiry in the supplied brief.
        return InquiryResult(
            "TopUpNet",
            customer_reference,
            Decimal("0"),
            details="Prepaid top-up; amount is supplied by customer",
        )

    async def pay(
        self,
        customer_reference: str,
        amount: Decimal,
        payment_reference: str,
    ) -> PaymentResult:
        if not isinstance(amount, Decimal) or not amount.is_finite() or amount <= 0:
            raise ValueError("amount must be a positive Decimal")
        payload = {
            "phone_number": customer_reference,
            "amount": format(amount, "f"),
            "client_reference": payment_reference,
            "callback_url": self.callback_url,
        }
        try:
            if self._client is None:
                self._client = httpx.AsyncClient(timeout=self.timeout)
            response = await self._client.post(f"{self.base_url}/topups", json=payload)
            if response.status_code in (400, 409, 422):
                raise BillerRejected(response.text or "TopUpNet rejected request")
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise BillerTimeout("TopUpNet acceptance response timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise BillerUnavailable(f"TopUpNet HTTP error {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise BillerUnavailable("TopUpNet is unavailable") from exc
        except ValueError as exc:
            if isinstance(exc, BillerRejected):
                raise
            raise BillerProtocolError("TopUpNet returned invalid JSON") from exc
        if (
            not isinstance(data, dict)
            or data.get("status") != "accepted"
            or not data.get("request_id")
        ):
            raise BillerProtocolError("Invalid TopUpNet acceptance response")
        return PaymentResult(
            "TopUpNet",
            str(data["request_id"]),
            PaymentStatus.ACCEPTED,
            "Accepted; awaiting asynchronous callback",
            data,
        )

    async def query_payment_status(self, payment_reference: str) -> PaymentResult:
        try:
            if self._client is None:
                self._client = httpx.AsyncClient(timeout=self.timeout)
            response = await self._client.get(f"{self.base_url}/topups/{payment_reference}")
            if response.status_code == 404:
                return PaymentResult(
                    "TopUpNet",
                    payment_reference,
                    PaymentStatus.UNKNOWN,
                    "TopUpNet payment not found",
                )
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise BillerTimeout("TopUpNet status query timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise BillerUnavailable(f"TopUpNet HTTP error {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise BillerUnavailable("TopUpNet is unavailable") from exc
        except ValueError as exc:
            raise BillerProtocolError("TopUpNet returned invalid JSON") from exc

        status_map = {
            "accepted": PaymentStatus.ACCEPTED,
            "success": PaymentStatus.COMPLETED,
            "completed": PaymentStatus.COMPLETED,
            "failed": PaymentStatus.FAILED,
        }
        raw_status = str(data.get("status", "")).lower()
        if raw_status not in status_map:
            raise BillerProtocolError("Invalid TopUpNet status response")
        return PaymentResult(
            "TopUpNet",
            str(data.get("request_id", payment_reference)),
            status_map[raw_status],
            f"TopUpNet status: {raw_status}",
            data,
        )

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None
