import os
from dataclasses import dataclass

from .aquaco import AquaCoAdapter
from .base import BillerAdapter
from .electroco import ElectroCoAdapter
from .topupnet import TopUpNetAdapter


@dataclass(frozen=True)
class BillerIntegrationSettings:
    electroco_url: str = "http://localhost:9000/electroco"
    electroco_secret: str = "local-dev-secret"
    aquaco_url: str = "http://localhost:9000/aquaco"
    topupnet_url: str = "http://localhost:9000/topupnet"
    topupnet_callback_url: str = "http://localhost:8000/callbacks/topupnet"
    biller_timeout_seconds: float = 10.0

    @classmethod
    def from_env(cls) -> "BillerIntegrationSettings":
        return cls(
            electroco_url=os.getenv("ELECTROCO_URL", "http://localhost:9000/electroco"),
            electroco_secret=os.getenv("ELECTROCO_SECRET", "local-dev-secret"),
            aquaco_url=os.getenv("AQUACO_URL", "http://localhost:9000/aquaco"),
            topupnet_url=os.getenv("TOPUPNET_URL", "http://localhost:9000/topupnet"),
            topupnet_callback_url=os.getenv(
                "TOPUPNET_CALLBACK_URL",
                "http://localhost:8000/callbacks/topupnet",
            ),
            biller_timeout_seconds=float(os.getenv("BILLER_TIMEOUT_SECONDS", "10.0")),
        )


class BillerFactory:
    """Registry-based Factory. Adding a biller means registering its adapter/config."""

    def __init__(self, adapters: dict[str, BillerAdapter] | None = None):
        self._adapters: dict[str, BillerAdapter] = {}
        for code, adapter in (adapters or {}).items():
            self.register(code, adapter)

    def register(self, biller_code: str, adapter: BillerAdapter) -> None:
        code = biller_code.strip().upper()
        if not code:
            raise ValueError("biller_code cannot be empty")
        if not isinstance(adapter, BillerAdapter):
            raise TypeError("adapter must implement BillerAdapter")
        if code in self._adapters:
            raise ValueError(f"Biller already registered: {code}")
        self._adapters[code] = adapter

    def get(self, biller_code: str) -> BillerAdapter:
        try:
            return self._adapters[biller_code.strip().upper()]
        except KeyError as exc:
            raise ValueError(f"Unsupported biller: {biller_code}") from exc

    def codes(self) -> tuple[str, ...]:
        return tuple(sorted(self._adapters))

    async def close_all(self) -> None:
        for adapter in self._adapters.values():
            await adapter.close()


def build_biller_factory(settings: BillerIntegrationSettings | None = None) -> BillerFactory:
    cfg = settings or BillerIntegrationSettings.from_env()
    timeout = getattr(cfg, "biller_timeout_seconds", 10.0)
    return BillerFactory(
        {
            "ELECTROCO": ElectroCoAdapter(cfg.electroco_url, cfg.electroco_secret, timeout),
            "AQUACO": AquaCoAdapter(cfg.aquaco_url, timeout),
            "TOPUPNET": TopUpNetAdapter(cfg.topupnet_url, cfg.topupnet_callback_url, timeout),
        }
    )
