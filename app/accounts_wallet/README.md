# Accounts and Wallet interface

Other modules should use `WalletService` from `app.accounts_wallet.service`.
Pass an SQLAlchemy `Session` to its constructor. Service methods flush changes
but do not commit; the caller owns the transaction and should commit or roll it
back.

## WalletService

- `get_balance(wallet_id: UUID) -> WalletBalance`: returns computed `available`
  and `held` `Decimal` balances.
- `credit(wallet_id: UUID, amount: Decimal, entry_type: str, description: str,
  payment_id: UUID | None = None) -> LedgerEntry`: appends a credit ledger entry.
  Supported entry types are `TOPUP`, `COMMISSION`, and `REFUND`. Raises
  `TypeError` for a non-`Decimal` amount and `ValueError` for a non-positive or
  non-finite amount or an unsupported entry type.
- `history(wallet_id: UUID) -> list[LedgerEntry]`: returns entries newest first.
- `hold_funds(wallet_id: UUID, amount: Decimal, payment_id: UUID) -> LedgerEntry`:
  appends a hold, enforcing funds, account status, and configured limits. A
  repeated hold for the same payment returns the existing entry. Raises
  `TypeError`, `ValueError`, `InsufficientFunds`, `AccountBlocked`,
  `LimitExceeded` (with a `.reason`), or `InvalidOperation`.
- `release_hold(payment_id: UUID) -> LedgerEntry`: releases an existing hold;
  repeated releases return the existing entry. Raises `InvalidOperation` when
  there is no hold or it cannot be released.
- `capture_hold(payment_id: UUID) -> LedgerEntry`: captures an existing hold.
  Raises `InvalidOperation` when there is no hold or it cannot be captured.
- `block(user_id: UUID, reason: str, actor_id: UUID,
  until: datetime | None = None) -> None`: blocks a user indefinitely when
  `until` is `None`, or until the given timestamp. Raises `InvalidOperation`
  when the user does not exist.
- `unblock(user_id: UUID, actor_id: UUID) -> None`: removes a user's block.
  Raises `InvalidOperation` when the user does not exist.
- `is_blocked(user_id: UUID) -> bool`: checks whether a user is currently
  blocked; an expired timed block returns `False`. Raises `InvalidOperation`
  when the user does not exist.

The service raises `InsufficientFunds`, `AccountBlocked`, `LimitExceeded`, and
`InvalidOperation` from `app.accounts_wallet.exceptions`.
