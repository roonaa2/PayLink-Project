"""Tables owned by the Accounts and Wallet module, exactly as in ER diagram
(docs/design/ER-diagram.puml): users, customers, agents, employees, wallets,
ledger_entries, audit_records, limit_policies.

Wallet balances are never stored: available = SUM(available_delta) and
held = SUM(held_delta) over a wallet's ledger_entries.
"""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

Money = Numeric(12, 2)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("id", "user_type", name="uq_users_id_user_type"),
        CheckConstraint(
            "user_type IN ('CUSTOMER','AGENT','EMPLOYEE','COMPANY')",
            name="ck_users_user_type",
        ),
        CheckConstraint("status IN ('ACTIVE','BLOCKED')", name="ck_users_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(20), unique=True)
    user_type: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="ACTIVE")
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    wallet: Mapped["Wallet | None"] = relationship(back_populates="user", uselist=False)


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "user_type"], ["users.id", "users.user_type"]),
        CheckConstraint("user_type = 'CUSTOMER'", name="ck_customers_user_type"),
        CheckConstraint("verification_level IN ('BASIC','VERIFIED')", name="ck_customers_level"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    user_type: Mapped[str] = mapped_column(String(10), default="CUSTOMER")
    verification_level: Mapped[str] = mapped_column(String(10), default="BASIC")


class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "user_type"], ["users.id", "users.user_type"]),
        CheckConstraint("user_type = 'AGENT'", name="ck_agents_user_type"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    user_type: Mapped[str] = mapped_column(String(10), default="AGENT")
    shop_name: Mapped[str] = mapped_column(String(100))


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "user_type"], ["users.id", "users.user_type"]),
        CheckConstraint("user_type = 'EMPLOYEE'", name="ck_employees_user_type"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    user_type: Mapped[str] = mapped_column(String(10), default="EMPLOYEE")
    role: Mapped[str] = mapped_column(String(10))


class Wallet(Base):
    __tablename__ = "wallets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    currency: Mapped[str] = mapped_column(String(3), default="EGP")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(back_populates="wallet")
    entries: Mapped[list["LedgerEntry"]] = relationship(back_populates="wallet")


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        # one HOLD / CAPTURE / RELEASE per payment: a repeated call cannot add a second one.
        # (payment_id is NULL for top-ups, and NULLs count as different in PostgreSQL.)
        UniqueConstraint("wallet_id", "payment_id", "entry_type", name="uq_ledger_wallet_payment_type"),
        CheckConstraint(
            "entry_type IN ('TOPUP','HOLD','CAPTURE','RELEASE','FEE','COMMISSION','REFUND')",
            name="ck_ledger_entry_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    wallet_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("wallets.id"))
    # TODO: add ForeignKey("payments.id") in a later migration, once the Payment module's
    # payments table exists. Kept as a plain column for now so your migration can run first.
    payment_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    entry_type: Mapped[str] = mapped_column(String(15))
    available_delta: Mapped[Decimal] = mapped_column(Money)
    held_delta: Mapped[Decimal] = mapped_column(Money)
    description: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    wallet: Mapped[Wallet] = relationship(back_populates="entries")


class AuditRecord(Base):
    __tablename__ = "audit_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(50))
    target_ref: Mapped[str] = mapped_column(String(60))
    reason: Mapped[str] = mapped_column(String(255))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LimitPolicy(Base):
    __tablename__ = "limit_policies"
    __table_args__ = (
        CheckConstraint("verification_level IN ('BASIC','VERIFIED')", name="ck_limit_level"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    verification_level: Mapped[str] = mapped_column(String(10), unique=True)
    min_single_payment: Mapped[Decimal] = mapped_column(Money)
    max_single_payment: Mapped[Decimal] = mapped_column(Money)
    daily_limit: Mapped[Decimal] = mapped_column(Money)