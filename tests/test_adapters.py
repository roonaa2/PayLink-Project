from decimal import Decimal

import httpx
import pytest

from app.biller_integration.aquaco import AquaCoAdapter
from app.biller_integration.electroco import ElectroCoAdapter
from app.biller_integration.errors import BillerRejected, BillerTimeout
from app.biller_integration.models import PaymentStatus
from app.biller_integration.topupnet import TopUpNetAdapter
from mock_billers.app import app as mock_app


@pytest.fixture
def mock_transport():
    return httpx.ASGITransport(app=mock_app)


async def test_electroco_v2_inquiry_payment_and_status(mock_transport):
    async with httpx.AsyncClient(transport=mock_transport, base_url="http://mock") as client:
        adapter = ElectroCoAdapter("http://mock/electroco", "local-dev-secret", client=client)
        inquiry = await adapter.inquire("METER-1")
        result = await adapter.pay("METER-1", Decimal("350.00"), "PAY-1")
        status = await adapter.query_payment_status("PAY-1")
    assert inquiry.amount == Decimal("350.00")
    assert result.status == PaymentStatus.COMPLETED
    assert status.status == PaymentStatus.COMPLETED


async def test_electroco_timeout_raises_biller_timeout(monkeypatch):
    monkeypatch.setenv("ELECTROCO_DELAY_SECONDS", "0.2")
    transport = httpx.ASGITransport(app=mock_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://mock", timeout=0.05) as client:
        adapter = ElectroCoAdapter(
            "http://mock/electroco",
            "local-dev-secret",
            timeout=0.05,
            client=client,
        )
        with pytest.raises(BillerTimeout):
            await adapter.pay("METER-1", Decimal("350.00"), "PAY-SLOW")


async def test_electroco_rejects_non_positive_payment():
    adapter = ElectroCoAdapter("http://mock/electroco", "local-dev-secret")
    with pytest.raises(ValueError):
        await adapter.pay("METER-1", Decimal("0"), "PAY-ZERO")


async def test_aquaco_xml_inquiry_overpayment_rejection_and_status(mock_transport, monkeypatch):
    monkeypatch.setenv("AQUACO_DELAY_SECONDS", "0")
    async with httpx.AsyncClient(transport=mock_transport, base_url="http://mock") as client:
        adapter = AquaCoAdapter("http://mock/aquaco", client=client)
        inquiry = await adapter.inquire("WATER-1")
        assert inquiry.amount == Decimal("120.00")
        with pytest.raises(BillerRejected):
            await adapter.pay("WATER-1", Decimal("121"), "PAY-2")
        paid = await adapter.pay("WATER-1", Decimal("120"), "PAY-3")
        status = await adapter.query_payment_status("PAY-3")
    assert paid.status == PaymentStatus.COMPLETED
    assert status.status == PaymentStatus.COMPLETED


async def test_topupnet_returns_accepted_not_completed(mock_transport, monkeypatch):
    monkeypatch.setenv("TOPUPNET_AUTO_CALLBACK", "false")
    async with httpx.AsyncClient(transport=mock_transport, base_url="http://mock") as client:
        adapter = TopUpNetAdapter(
            "http://mock/topupnet",
            "http://paylink/callback",
            client=client,
        )
        result = await adapter.pay("01012345678", Decimal("25.50"), "PAY-4")
        status = await adapter.query_payment_status("PAY-4")
    assert result.status == PaymentStatus.ACCEPTED
    assert status.status == PaymentStatus.ACCEPTED
