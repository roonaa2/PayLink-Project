from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounts_wallet.exceptions import PermissionDenied
from app.accounts_wallet.models import (
    Agent,
    AuditRecord,
    Customer,
    Employee,
    User,
    Wallet,
)
from app.accounts_wallet.schemas import (
    AgentAccountResponse,
    AgentRegistrationRequest,
    BlockStatusResponse,
    BlockUserRequest,
    CustomerAccountResponse,
    CustomerRegistrationRequest,
    CustomerUpgradeRequest,
    CustomerUpgradeResponse,
    LedgerEntryResponse,
    TopUpRequest,
    UnblockUserRequest,
    WalletBalanceResponse,
)
from app.accounts_wallet.service import WalletService
from app.database import get_session

router = APIRouter(tags=["Accounts and Wallet"])


@router.post(
    "/users/register",
    response_model=CustomerAccountResponse,
    status_code=201,
    summary="Register customer",
)
def register_customer(
    payload: CustomerRegistrationRequest,
    session: Annotated[Session, Depends(get_session)],
) -> CustomerAccountResponse:
    if session.scalar(select(User.id).where(User.phone == payload.phone)) is not None:
        raise HTTPException(status_code=409, detail="Phone number is already registered")

    user = User(
        name=payload.name,
        phone=payload.phone,
        user_type="CUSTOMER",
    )
    session.add(user)
    try:
        session.flush()
        customer = Customer(user_id=user.id, verification_level="BASIC")
        wallet = Wallet(user_id=user.id)
        session.add_all((customer, wallet))
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Customer registration conflicts with an existing account",
        ) from error

    return CustomerAccountResponse(
        user_id=user.id,
        wallet_id=wallet.id,
        verification_level=customer.verification_level,
    )


@router.post(
    "/agents/register",
    response_model=AgentAccountResponse,
    status_code=201,
    summary="Register agent (shop)",
)
def register_agent(
    payload: AgentRegistrationRequest,
    session: Annotated[Session, Depends(get_session)],
) -> AgentAccountResponse:
    """Same steps as register_customer; the wallet receives the 40% commission."""
    if session.scalar(select(User.id).where(User.phone == payload.phone)) is not None:
        raise HTTPException(status_code=409, detail="Phone number is already registered")

    user = User(name=payload.name, phone=payload.phone, user_type="AGENT")
    session.add(user)
    try:
        session.flush()
        agent = Agent(user_id=user.id, shop_name=payload.shop_name)
        wallet = Wallet(user_id=user.id)
        session.add_all((agent, wallet))
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail="Phone number is already registered") from error

    return AgentAccountResponse(user_id=user.id, wallet_id=wallet.id, shop_name=agent.shop_name)


@router.post(
    "/users/{user_id}/upgrade",
    response_model=CustomerUpgradeResponse,
    summary="Approve customer verification upgrade",
)
def upgrade_customer(
    user_id: UUID,
    payload: CustomerUpgradeRequest,
    session: Annotated[Session, Depends(get_session)],
) -> CustomerUpgradeResponse:
    customer = session.get(Customer, user_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")

    admin = session.scalar(
        select(Employee).where(
            Employee.user_id == payload.actor_id,
            Employee.role == "ADMIN",
        )
    )
    if admin is None:
        raise HTTPException(status_code=403, detail="Admin approval is required")

    if customer.verification_level != "VERIFIED":
        old_level = customer.verification_level
        customer.verification_level = "VERIFIED"
        session.add(
            AuditRecord(
                actor_id=payload.actor_id,
                action="CUSTOMER_VERIFIED",
                target_ref=str(user_id),
                reason="Verification approved by admin",
                old_value=old_level,
                new_value="VERIFIED",
            )
        )
        session.commit()

    return CustomerUpgradeResponse(
        user_id=user_id,
        verification_level=customer.verification_level,
    )


@router.get(
    "/wallets/{wallet_id}",
    response_model=WalletBalanceResponse,
    summary="Get wallet balance",
)
def get_wallet_balance(
    wallet_id: UUID,
    session: Annotated[Session, Depends(get_session)],
) -> WalletBalanceResponse:
    if session.get(Wallet, wallet_id) is None:
        raise HTTPException(status_code=404, detail="Wallet not found")

    balance = WalletService(session).get_balance(wallet_id)
    return WalletBalanceResponse(
        wallet_id=wallet_id,
        available=balance.available,
        held=balance.held,
    )


@router.get(
    "/wallets/{wallet_id}/transactions",
    response_model=list[LedgerEntryResponse],
    summary="List wallet transactions",
)
def list_wallet_transactions(
    wallet_id: UUID,
    session: Annotated[Session, Depends(get_session)],
) -> list[LedgerEntryResponse]:
    if session.get(Wallet, wallet_id) is None:
        raise HTTPException(status_code=404, detail="Wallet not found")
    return WalletService(session).history(wallet_id)


@router.post(
    "/wallets/{wallet_id}/top-up",
    response_model=LedgerEntryResponse,
    status_code=201,
    summary="Top up wallet",
)
def top_up_wallet(
    wallet_id: UUID,
    payload: TopUpRequest,
    session: Annotated[Session, Depends(get_session)],
) -> LedgerEntryResponse:
    if session.get(Wallet, wallet_id) is None:
        raise HTTPException(status_code=404, detail="Wallet not found")

    entry = WalletService(session).credit(
        wallet_id=wallet_id,
        amount=payload.amount,
        entry_type="TOPUP",
        description=f"Top-up via {payload.source.value}",
    )
    session.commit()
    return entry


@router.post(
    "/users/{user_id}/block",
    response_model=BlockStatusResponse,
    summary="Block user",
)
def block_user(
    user_id: UUID,
    payload: BlockUserRequest,
    session: Annotated[Session, Depends(get_session)],
) -> BlockStatusResponse:
    if session.get(User, user_id) is None:
        raise HTTPException(status_code=404, detail="User not found")

    try:
        WalletService(session).block(
            user_id=user_id,
            reason=payload.reason,
            actor_id=payload.actor_id,
            until=payload.until,
        )
    except PermissionDenied as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    session.commit()
    return BlockStatusResponse(
        user_id=user_id,
        blocked=True,
        blocked_until=payload.until,
    )


@router.post(
    "/users/{user_id}/unblock",
    response_model=BlockStatusResponse,
    summary="Unblock user",
)
def unblock_user(
    user_id: UUID,
    payload: UnblockUserRequest,
    session: Annotated[Session, Depends(get_session)],
) -> BlockStatusResponse:
    if session.get(User, user_id) is None:
        raise HTTPException(status_code=404, detail="User not found")

    try:
        WalletService(session).unblock(
            user_id=user_id,
            actor_id=payload.actor_id,
            reason=payload.reason,
        )
    except PermissionDenied as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    session.commit()
    return BlockStatusResponse(user_id=user_id, blocked=False)
