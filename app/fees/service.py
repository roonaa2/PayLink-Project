"""Fees and commissions (Strategy pattern)."""
import json
from datetime import date
from decimal import ROUND_HALF_UP, Decimal


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# One strategy per fee type. Each takes (amount, rule) and returns the fee.
def fixed(amount, rule):
    return Decimal(rule["fee"])


def percentage(amount, rule):
    return max(amount * Decimal(rule["rate"]), Decimal(rule["minimum"]))


def tiered(amount, rule):
    low = amount <= Decimal(rule["threshold"])
    return Decimal(rule["low" if low else "high"])


STRATEGIES = {"fixed": fixed, "percentage": percentage, "tiered": tiered}


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def _on_promotion(promotion, biller: str, day: date) -> bool:
    if not promotion or promotion["biller"] != biller:
        return False
    start = date.fromisoformat(promotion["start"])
    end = date.fromisoformat(promotion["end"])
    return start <= day <= end


def quote_fee(config: dict, biller: str, category: str, amount: Decimal, day: date) -> Decimal:
    if not isinstance(amount, Decimal):
        raise TypeError("amount must be Decimal")
    if _on_promotion(config.get("promotion"), biller, day):
        return Decimal("0.00")
    rule = config["rules"][category]
    return money(STRATEGIES[rule["type"]](amount, rule))


def commission(config: dict, fee: Decimal) -> Decimal:
    return money(fee * Decimal(config["commission_rate"]))
def pay_commission(wallet, config: dict, agent_id, fee: Decimal, payment_id) -> Decimal:
    """Credit the agent's commission through the wallet. No agent or no fee: nothing."""
    amount = commission(config, fee)
    if agent_id is None or amount == 0:
        return Decimal("0.00")
    wallet.credit_commission(agent_id, amount, payment_id)
    return amount