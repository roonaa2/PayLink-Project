import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation

import httpx

from .base import BillerAdapter
from .errors import BillerProtocolError, BillerRejected, BillerTimeout, BillerUnavailable
from .models import InquiryResult, PaymentResult, PaymentStatus


def _xml_text(parent: ET.Element, name: str, value: str) -> None:
    ET.SubElement(parent, name).text = value


class AquaCoAdapter(BillerAdapter):
    """AquaCo's SOAP-style XML contract is isolated in this adapter."""

    def __init__(
        self,
        base_url: str,
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client = client
        self._owns_client = client is None

    async def _send(self, path: str, root: ET.Element) -> ET.Element:
        body = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        try:
            if self._client is None:
                self._client = httpx.AsyncClient(timeout=self.timeout)
            response = await self._client.post(
                f"{self.base_url}{path}",
                content=body,
                headers={"Content-Type": "text/xml; charset=utf-8"},
            )
            if response.status_code in (400, 409, 422):
                raise BillerRejected(response.text or "AquaCo rejected request")
            response.raise_for_status()
            return ET.fromstring(response.content)
        except httpx.TimeoutException as exc:
            raise BillerTimeout("AquaCo response timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise BillerUnavailable(f"AquaCo HTTP error {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise BillerUnavailable("AquaCo is unavailable") from exc
        except ET.ParseError as exc:
            raise BillerProtocolError("AquaCo returned invalid XML") from exc

    @staticmethod
    def _check(root: ET.Element) -> None:
        code = root.findtext("ResultCode")
        if code != "00":
            reason = root.findtext("Description") or f"AquaCo error code {code}"
            raise BillerRejected(reason)

    async def inquire(self, customer_reference: str) -> InquiryResult:
        root = ET.Element("InquiryRequest")
        _xml_text(root, "WaterAccount", customer_reference)
        response = await self._send("/soap/inquiry", root)
        try:
            self._check(response)
            amount = Decimal(response.findtext("OutstandingAmount", ""))
            account = response.findtext("WaterAccount") or customer_reference
            return InquiryResult("AquaCo", account, amount, details="Water bill")
        except BillerRejected:
            raise
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise BillerProtocolError("Invalid AquaCo inquiry response") from exc

    async def pay(
        self,
        customer_reference: str,
        amount: Decimal,
        payment_reference: str,
    ) -> PaymentResult:
        if not isinstance(amount, Decimal) or not amount.is_finite() or amount <= 0:
            raise ValueError("amount must be a positive Decimal")
        root = ET.Element("PaymentRequest")
        _xml_text(root, "WaterAccount", customer_reference)
        _xml_text(root, "PaidAmount", format(amount, "f"))
        _xml_text(root, "PayLinkReference", payment_reference)
        response = await self._send("/soap/payment", root)
        self._check(response)
        return PaymentResult(
            "AquaCo",
            response.findtext("ReceiptNumber") or payment_reference,
            PaymentStatus.COMPLETED,
            response.findtext("Description") or "Payment completed",
        )

    async def query_payment_status(self, payment_reference: str) -> PaymentResult:
        root = ET.Element("StatusRequest")
        _xml_text(root, "PayLinkReference", payment_reference)
        response = await self._send("/soap/status", root)
        code = response.findtext("ResultCode")
        if code == "00":
            status = PaymentStatus.COMPLETED
        elif code == "A04":
            status = PaymentStatus.UNKNOWN
        else:
            status = PaymentStatus.FAILED
        return PaymentResult(
            "AquaCo",
            response.findtext("ReceiptNumber") or payment_reference,
            status,
            response.findtext("Description") or f"AquaCo status {code}",
        )

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None
