from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from .service import load_config, quote_fee

router = APIRouter(prefix="/fees", tags=["Fees"])

CONFIG_PATH = Path(__file__).with_name("fees_config.json")


@router.get("/quote")
def get_quote(
    biller: str,
    category: Literal["electricity", "water", "mobile", "internet"],
    amount: Annotated[Decimal, Query(gt=0, decimal_places=2)],
):
    config = load_config(CONFIG_PATH)
    fee = quote_fee(config, biller, category, amount, datetime.now(UTC).date())
    return {"fee": str(fee), "total": f"{amount + fee:.2f}"}