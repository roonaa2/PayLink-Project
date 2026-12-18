import json
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from .service import STRATEGIES, load_config, quote_fee

router = APIRouter(prefix="/fees", tags=["Fees"])

CONFIG_PATH = Path(__file__).with_name("config.json")
CATEGORIES = ("electricity", "water", "mobile", "internet")

def get_config_path() -> Path:
    return CONFIG_PATH


ConfigPath = Annotated[Path, Depends(get_config_path)]


@router.get("/quote")
def get_quote(
    biller: str,
    category: Literal["electricity", "water", "mobile", "internet"],
    amount: Annotated[Decimal, Query(gt=0, decimal_places=2)],
    path: ConfigPath,
):
    config = load_config(path)
    fee = quote_fee(config, biller, category, amount, datetime.now(UTC).date())
    return {"fee": str(fee), "total": f"{amount + fee:.2f}"}


@router.get("/config")
def read_config(path: ConfigPath):
    return load_config(path)


# TODO: this endpoint needs the admin check from the Accounts module (FR-24).
@router.put("/config")
def update_config(new_config: dict, path: ConfigPath):
    try:
        for category in CATEGORIES:
            rule = new_config["rules"][category]
            if rule["type"] not in STRATEGIES:
                raise ValueError(f"unknown fee type for {category}")
            for amount in ("10.00", "250.00"):
                quote_fee(new_config, "check", category, Decimal(amount), datetime.now(UTC).date())
        Decimal(new_config["commission_rate"])
    except (KeyError, ValueError, TypeError, InvalidOperation) as error:
        raise HTTPException(422, f"invalid fee configuration: {error}") from error
    path.write_text(json.dumps(new_config, indent=2), encoding="utf-8")
    return new_config
