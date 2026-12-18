from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class WalletBalanceResponse(BaseModel):
    wallet_id: UUID
    available: Decimal
    held: Decimal


class LedgerEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    wallet_id: UUID
    payment_id: UUID | None
    entry_type: str
    available_delta: Decimal
    held_delta: Decimal
    description: str
    created_at: datetime


class TopUpSource(str, Enum):
    SIMULATED_CARD = "SIMULATED_CARD"
    AGENT_CASH = "AGENT_CASH"


class TopUpRequest(BaseModel):
    amount: Decimal = Field(gt=0)
    source: TopUpSource


class BlockUserRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=255)
    actor_id: UUID
    until: datetime | None = None


class UnblockUserRequest(BaseModel):
    actor_id: UUID
    reason: str = Field(min_length=1, max_length=255)


class BlockStatusResponse(BaseModel):
    user_id: UUID
    blocked: bool
    blocked_until: datetime | None = None


class CustomerRegistrationRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=1, max_length=20)


class CustomerAccountResponse(BaseModel):
    user_id: UUID
    wallet_id: UUID
    verification_level: str


class AgentRegistrationRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=1, max_length=20)
    shop_name: str = Field(min_length=1, max_length=100)


class AgentAccountResponse(BaseModel):
    user_id: UUID
    wallet_id: UUID
    shop_name: str


class CustomerUpgradeRequest(BaseModel):
    actor_id: UUID


class CustomerUpgradeResponse(BaseModel):
    user_id: UUID
    verification_level: str
