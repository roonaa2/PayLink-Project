# Alaa Mamdouh · Quality, CI and Interaction Design

## Phase 1

### User stories US-22 to US-28

Seven user stories, one per requirement, with given/when/then criteria: notifications and retries, editable fees and limits, audit log, daily reconciliation, refunds and daily totals.

- **One story per requirement.** It makes coverage easy to check against FR-22 to FR-28.
- **Concrete numbers in the criteria.** For example, "retried 3 times, then marked undelivered", so every criterion can become a test (hard case 5).

> **Why:** the stories had to be testable, because Phase 2 tests and hard cases come directly from them.

### GitHub Actions CI and FastAPI skeleton

The workflow in `.github/workflows/ci.yml` runs on every push: set up Python 3.12, install dependencies, build check, lint with `ruff`, test with `pytest`. The skeleton is `app/main.py` with `GET /` and a first test in `tests/test_main.py`.

- **Lint and test on every push.** Problems show up before review, not after merge.
- **A first real test from day one.** The pipeline has something to run, and the team has a pattern for later tests.

> **Why:** the brief asks for a pipeline that builds, lints and tests, and FastAPI gives OpenAPI documentation for free.

### Sequence diagrams: pay a bill and refund a failed payment

Files: `docs/design/sequence-pay-a-bill.mmd` and `docs/design/sequence-refund-failed-payment.mmd`.

@diagram docs/design/sequence-pay-a-bill.mmd

@diagram docs/design/sequence-refund-failed-payment.mmd

#### Why the diagrams are this way

| Design choice | Why | Requirement |
|---|---|---|
| **Fee and fraud checks before the biller call** | The customer sees the total first and bad payments stop early | FR-8, FR-16, FR-18 |
| **Funds are held before the biller is called** | A slow or failed biller never leaves the customer charged for nothing | FR-11, hard cases 2 and 3 |
| **Refusal releases the hold through the ledger and notifies the customer** | Every money movement is recorded and the customer gets a clear reason | FR-5, FR-22 |

#### The AI error I fixed

The first diagram (prompt log entry 1) deducted money from the wallet directly, with no hold, no ledger, no Unknown path and no notifications. I asked again, naming fees, fraud checks and holding funds before the biller call.

## Phase 2

Part 4: Catalog, Fees and Notifications. Branch `alaa_dev`.

### Fees and agent commission (FR-16, FR-17)

Code in `app/fees/`: `service.py`, `config.json` and `router.py` (`GET /fees/quote`). Tests: `tests/test_fees.py` and `tests/test_fees_api.py`.

- **Strategy pattern.** Each fee type (fixed, percentage, tiered) is one function chosen from the config. A new fee type is a new function and one entry, with no change to `quote_fee`.
- **Rules in configuration.** Amounts, rates, the promotion dates and the 40% commission are in `config.json`, as the brief requires.
- **Decimal, never float.** `quote_fee` refuses a float with a `TypeError`. Rounding is half up to 2 places (my choice, to confirm with the team).
- **Promotion is checked first.** Inside its start and end dates (both included), the chosen biller's fee is 0.

> **Why:** fees change often and must be exact, so the rules live in data and the calculation lives in one small, tested place.

### Biller catalog (FR-6, FR-7)

Code in `app/biller_catalog/` and the Alembic migration in `migrations/`. Tests: `tests/test_catalog.py`.

- **Billers and their required fields are stored in PostgreSQL.** Admins add, edit and disable billers; customers list active billers with the fields each needs (meter number, phone number).
- **Min and max amounts are validated.** A biller with min above max is refused with 422, and a duplicate code with 409.
- **Schema by migration.** The tables are created by `alembic upgrade head`, so anyone can rebuild them from the repository.

> **Why:** adding a biller should be data, not code, which supports hard case 8.


### Notifications with retries (FR-22, FR-23, hard case 5)

Code in `app/notifications/`: `service.py`, `broker.py` and `worker.py`. Tests: `tests/test_notifications.py` and `tests/test_broker.py`.

- **Observer pattern.** `PaymentEvents` is the subject; SMS and push are observers. A new channel is one `subscribe` call, and one failing channel does not stop the others.
- **3 retries, then undelivered.** If the provider is down, the message is tried once and retried 3 times, then marked `undelivered`. No error reaches the payment (hard case 5).
- **RabbitMQ and a separate worker.** The payment publishes an event to a durable queue and the worker sends the messages, so a slow SMS provider never delays a payment. This is the event-driven part.

> **Why:** a payment must complete even when notifications fail, so sending is moved out of the payment request.

### Reconciliation (FR-26, hard case 7)

Code in `app/reconciliation/service.py`. Tests: `tests/test_reconciliation.py`.

- **Compare by reference.** The settlement file is matched with our payments and three kinds of difference are reported: missing in the file, missing in PayLink, and different amount.
- **The file format is my assumption** (`reference,amount`) and has to be agreed with the mock billers.

> **Why:** the biller's file is the other side's truth, so differences must be listed, not guessed.



### The AI errors I fixed

- **Entry 14:** the AI proposed a maximum fee for mobile top-ups. The brief says 1.5% with a minimum of 1 EGP and no maximum, so I rejected it.
- **Entry 17:** the AI guessed a corrupted Docker installation for the PostgreSQL `exec format error`. A reset did not help; a test showed `postgres:16-alpine` runs, so we changed the image.
- **Entry 18:** the broker test passed with a fake channel, but the real worker crashed because RabbitMQ 4 refuses a temporary queue. We made the queue durable.

### TDD and AI use

The first fee tests were written together with the fee code, so they are not TDD evidence. For the fee endpoint, catalog, notifications, broker and reconciliation, the failing test was committed before the code. Claude wrote most of the code and tests for this part; I ran them, fixed the setup problems and reviewed the results.