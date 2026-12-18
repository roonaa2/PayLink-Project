 

### Docker PostgreSQL connection

- **What:** I connected the app to PostgreSQL through `app/database.py` and the `db` service in `docker-compose.yml`.
- **Why:** This satisfies NFR-1 by running the application and database in a stable Docker environment with a real PostgreSQL connection.
- **AI error I fixed:** None recorded for this item.

### Models and Alembic migrations

- **What:** I defined the eight Accounts and Wallet tables in `app/accounts_wallet/models.py` and created them in `alembic/versions/ba491d869439_create_accounts_wallet_tables.py`.
- **Why:** The models and migration satisfy FR-2 to FR-5 and NFR-4 by storing account types, wallets, ledger entries, limits and audit data consistently.
- **AI error I fixed:** None recorded for this item.

### Ledger-based balances and credit

- **What:** I implemented balance sums and credit entries in `app/accounts_wallet/service.py`, using `LedgerEntry` values in `app/accounts_wallet/models.py`.
- **Why:** Ledger entries satisfy FR-3 and FR-5, and NFR-4, because available and held balances are derived instead of stored as mutable values.
- **AI error I fixed:** None recorded for this item.

### Hold, release and capture

- **What:** I implemented hold, release and capture operations in `app/accounts_wallet/service.py`, with tests in `tests/test_holds.py`.
- **Why:** These operations satisfy FR-12 and the payment lifecycle, by moving available funds to held funds and then releasing or capturing them.
- **AI error I fixed:** None recorded for this item.

### Hard case 4: simultaneous payments

- **What:** I protected each wallet hold with a PostgreSQL row lock in `app/accounts_wallet/service.py`, and tested it in `tests/test_concurrency.py`.
- **Why:** This handles hard case 4, when two payments arrive at once, so only enough funds for one payment can be held and the wallet cannot be overspent.
- **AI error I fixed:** None recorded for this item.

### Limits and blocking

- **What:** I implemented verification limits and account blocking in `app/accounts_wallet/service.py`, with tests in `tests/test_limits_blocking.py`.
- **Why:** This satisfies FR-18, FR-19 and FR-21, and prevents holds for blocked users or payments outside allowed limits.
- **AI error I fixed:** None recorded for this item.

### Audit log

- **What:** I added the `AuditRecord` model and block or unblock audit entries in `app/accounts_wallet/models.py` and `app/accounts_wallet/service.py`.
- **Why:** This satisfies NFR-4, because a record stores the actor, action, target, reason and old and new values.
- **AI error I fixed:** None recorded for this item.

### FastAPI endpoints

- **What:** I implemented wallet and account endpoints in `app/accounts_wallet/router.py` and request or response models in `app/accounts_wallet/schemas.py`.
- **Why:** The endpoints satisfy FR-3, FR-4 and FR-21 by exposing balance, transaction history, top-up, block and unblock operations.
- **AI error I fixed:** None recorded for this item.

### Tests and coverage

- **What:** I added Accounts and Wallet tests under `tests/`, especially `tests/test_balance_credit.py`, `tests/test_holds.py`, `tests/test_limits_blocking.py` and `tests/test_concurrency.py`.
- **Why:** The tests verify FR-3, FR-5, FR-12, FR-18, FR-19 and FR-21, and hard case 4, through balance, hold, limit and concurrency cases.
- **AI error I fixed:** None recorded for this item.

### Postgres service in CI

- **What:** I used a PostgreSQL 16 service in `.github/workflows/ci.yml` and passed the test database URL to pytest.
- **Why:** This satisfies NFR-5 by testing migrations and database operations on the same PostgreSQL type used by the Docker application.
- **AI error I fixed:** None recorded for this item.
 