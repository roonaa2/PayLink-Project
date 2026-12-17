"""TEMPORARY: a pretend wallet and accounts, until the Accounts and Wallet module is on main.

Every new customer starts with the same balance, kept only in memory. Delete this file when
integrations.py connects the real module.
"""
import threading
import uuid
from decimal import Decimal

from .ports import InsufficientFunds

START_BALANCE = Decimal("20000.00")
MIN_PAYMENT, MAX_PAYMENT = Decimal("5.00"), Decimal("10000.00")


class StandInWallet:
    def __init__(self):
        self.lock = threading.Lock()
        self.available: dict[uuid.UUID, Decimal] = {}
        self.holds: dict[uuid.UUID, tuple[uuid.UUID, Decimal]] = {}

    def hold_funds(self, customer_id: uuid.UUID, amount: Decimal, payment_id: uuid.UUID) -> None:
        with self.lock:
            available = self.available.get(customer_id, START_BALANCE)
            if amount > available:
                raise InsufficientFunds
            self.available[customer_id] = available - amount
            self.holds[payment_id] = (customer_id, amount)

    def capture_hold(self, payment_id: uuid.UUID) -> None:
        with self.lock:
            self.holds.pop(payment_id, None)

    def release_hold(self, payment_id: uuid.UUID) -> None:
        with self.lock:
            if payment_id in self.holds:
                customer_id, amount = self.holds.pop(payment_id)
                self.available[customer_id] += amount

    def refund(self, customer_id: uuid.UUID, amount: Decimal, payment_id: uuid.UUID) -> None:
        with self.lock:
            self.available[customer_id] = self.available.get(customer_id, START_BALANCE) + amount


class StandInAccounts:
    def refusal_reason(self, customer_id: uuid.UUID, amount: Decimal) -> str | None:
        if not MIN_PAYMENT <= amount <= MAX_PAYMENT:
            return f"A payment must be {MIN_PAYMENT} to {MAX_PAYMENT} EGP"
        return None

    def phone_of(self, customer_id: uuid.UUID) -> str:
        return "01000000000"
