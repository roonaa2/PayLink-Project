from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.accounts_wallet.models import User, Wallet
from app.accounts_wallet.schemas import (
    BlockStatusResponse,
    BlockUserRequest,
    LedgerEntryResponse,
    TopUpRequest,
    UnblockUserRequest,
    WalletBalanceResponse,
)
from app.accounts_wallet.service import WalletService
from app.database import get_session

router = APIRouter(tags=["Accounts and Wallet"])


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
    if session.get(User, payload.actor_id) is None:
        raise HTTPException(status_code=404, detail="Actor not found")

    WalletService(session).block(
        user_id=user_id,
        reason=payload.reason,
        actor_id=payload.actor_id,
        until=payload.until,
    )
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
    if session.get(User, payload.actor_id) is None:
        raise HTTPException(status_code=404, detail="Actor not found")

    WalletService(session).unblock(user_id=user_id, actor_id=payload.actor_id)
    session.commit()
    return BlockStatusResponse(user_id=user_id, blocked=False)
