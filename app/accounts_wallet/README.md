# Accounts and Wallet interface

Other modules should use `WalletService` from `app.accounts_wallet.service`.
Pass an SQLAlchemy `Session` to its constructor. Service methods flush changes
but do not commit; the caller owns the transaction and should commit or roll it
back.

## WalletService

- `get_balances(wallet_id: UUID) -> WalletBalance`: returns computed `available`
  and `held` `Decimal` balances. `get_balance` remains as a compatibility alias.
- `get_company_wallet_id(session: Session) -> UUID`: returns the PayLink fee
  income wallet ID seeded by Alembic. Raises `InvalidOperation` if the seed is
  missing.
- `check_limits(wallet_id: UUID, amount: Decimal) -> None`: checks the configured
  single-payment and daily limits.
- `credit(wallet_id: UUID, amount: Decimal, entry_type: str, description: str,
  payment_id: UUID | None = None) -> LedgerEntry`: appends a credit ledger entry.
  Supported entry types are `TOPUP`, `COMMISSION`, and `REFUND`. Each created
  ledger entry also creates an audit record attributed to the wallet owner. Raises
  `TypeError` for a non-`Decimal` amount and `ValueError` for a non-positive or
  non-finite amount or an unsupported entry type.
- `history(wallet_id: UUID) -> list[LedgerEntry]`: returns entries newest first.
- `hold(wallet_id: UUID, amount: Decimal, payment_id: UUID) -> LedgerEntry`:
  appends a hold, enforcing funds, account status, and configured limits. A
  repeated hold for the same payment returns the existing entry. Raises
  `TypeError`, `ValueError`, `InsufficientFunds`, `AccountBlocked`,
  `LimitExceeded` (with a `.reason`), or `InvalidOperation`. `hold_funds` remains
  as a compatibility alias.
- `release(payment_id: UUID) -> LedgerEntry`: releases an existing hold;
  repeated releases return the existing entry. Raises `InvalidOperation` when
  there is no hold or it cannot be released. `release_hold` remains as a
  compatibility alias.
- `capture(payment_id: UUID) -> LedgerEntry`: captures an existing hold.
  Raises `InvalidOperation` when there is no hold or it cannot be captured.
- `refund(payment_id: UUID) -> LedgerEntry`: credits the amount from a captured
  hold. Repeated refunds return the existing entry; a payment without a capture
  cannot be refunded. `capture_hold` remains as a compatibility alias for capture.
- `block(user_id: UUID, reason: str, actor_id: UUID,
  until: datetime | None = None) -> None`: blocks a user indefinitely when
  `until` is `None`, or until the given timestamp. Only employees with role
  `SUPPORT` or `ADMIN` may block. Raises `PermissionDenied` for another actor
  and `InvalidOperation` when the user does not exist.
- `unblock(user_id: UUID, actor_id: UUID, reason: str) -> None`: removes a
  user's block and records the supplied reason. Only employees with role
  `SUPPORT` or `ADMIN` may unblock.
- `is_blocked(user_id: UUID) -> bool`: checks whether a user is currently
  blocked. When a temporary block has expired, it activates the user and writes
  a `USER_AUTO_UNBLOCKED` audit record under the PayLink company user. The
  caller must commit to persist that automatic change and its audit record.

The service raises `InsufficientFunds`, `AccountBlocked`, `LimitExceeded`,
`InvalidOperation`, and `PermissionDenied` from
`app.accounts_wallet.exceptions`.

The velocity block uses `PAYLINK_VELOCITY_PAYMENT_THRESHOLD`,
`PAYLINK_VELOCITY_WINDOW_SECONDS`, and `PAYLINK_VELOCITY_BLOCK_SECONDS`, which
default to 5 payments, 60 seconds, and 600 seconds. A caller that catches the
velocity `AccountBlocked` exception must commit the session to persist the
block and its audit record; otherwise rolling back also undoes the block.

## Account routes

- `POST /users/register` creates a basic customer and wallet.
- `POST /users/{user_id}/upgrade` approves a customer's verification upgrade
  when the supplied actor is an employee with the `ADMIN` role. It records an
  audit entry. The current module has no authentication dependency, so callers
  must not treat a client-supplied actor ID as proof of identity.
- Block and unblock routes apply the same `SUPPORT`/`ADMIN` role check. Unblock
  requests must include a reason.
