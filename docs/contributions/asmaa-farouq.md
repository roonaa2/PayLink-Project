# Asmaa Farouq · Requirements and Product Lead

## Phase 1

### User stories US-8 to US-14

Bill inquiry, paying from the wallet, idempotency, the payment life cycle, holding funds, Unknown payments with re-query, and TopUpNet callbacks.

- **Failure paths in every story.** Each story has criteria for what goes wrong (bill not found, insufficient funds, biller timeout, duplicate callback), not only the happy path. The brief says "every step can fail", and hard cases 1, 2, 3 and 6 all fall in this block.
- **The brief's exact numbers.** 350.00 + 2.50 = 352.50, a 1,000 EGP wallet becoming 647.50, a 12-second answer against a 10-second timeout. A criterion with numbers can become an automated test with no guessing.
- **FR-13 split into US-13 and US-13.2.** "Becomes Unknown" and "is re-queried after 1, 5 and 15 minutes" are two behaviours with different triggers. Separate stories keep each one testable on its own.
- **A rule for a reused idempotency key (US-10).** The brief doesn't say what happens if the same key arrives with a different amount. I proposed rejecting it as a conflict, because processing it could charge twice, and marked it for the team to confirm.

### Requirements pack in the repository

- **A short problem summary and stakeholder table.** A first draft had six diagrams. I cut it to one diagram and one table, because the brief asks for a summary and the detail already lives in the stories.
- **All 29 stories moved into `requirements.md`.** The brief requires the pack in both the PDF and `/docs/requirements.md`, and the repository is what the TA grades. I fixed typos and moved misplaced criteria on the way.
- **FR number and priority on every story, plus a priority summary.** The brief requires Must / Should / Could. Linking each story to its FR shows nothing was dropped: 19 Must, 7 Should, 2 Could, matching the brief.

### Prompt log

- **A numbered table with a "Verdict and why" column.** The brief grades "honest verdicts", so every entry says accepted or fixed, and why.
- **A separate list of entries where the AI was wrong.** The brief requires at least 2. The list lets the TA find them without reading every row.
- **The full structured prompt in an appendix.** It is too long for a table cell, and it shows the structure the brief asks for: role, context, task, constraints and output format.

### Domain class diagram

File: `docs/design/class-diagram.md`. 16 classes and 4 enumerations, domain only.

@diagram docs/design/class-diagram.md

#### Why the class diagram is this way

| Design choice | Why | Requirement |
|---|---|---|
| **Wallet has no balance attribute.** `availableBalance()` and `heldBalance()` are methods that sum the wallet's ledger entries. | The brief says you never overwrite a balance directly. If the balance were a stored field, it could drift from the ledger, and nobody could explain the number. | FR-5, NFR-4 |
| **LedgerEntry has two amounts:** `availableDelta` and `heldDelta`. | A hold is one entry: available −352.50, held +352.50. Capture and release are single entries too. Both balances come from the same list, so they always agree. | FR-3, FR-12 |
| **Wallet ◆— LedgerEntry is composition.** | An entry has no meaning without its wallet, and the wallet controls how entries are added. That keeps the ledger append-only. | FR-5 |
| **LedgerEntry → Payment is 0..1.** | Most entries are caused by a payment, but a top-up or commission credit is not. Zero-or-one allows both, and still links every payment movement to its payment. | FR-4, FR-17 |
| **Abstract User with Customer, Agent and Employee.** Blocking lives on User, with a `blockedUntil` time. | All three log in and can be blocked, so the shared data is written once. `blockedUntil` covers both a support block and the automatic 10-minute velocity block, with no extra class. | FR-19, FR-21 |
| **User → Wallet is 0..1.** | Customers and agents have wallets (agents receive commission); employees do not. | FR-3, FR-17 |
| **Payment holds `idempotencyKey`, `reference`, `state` and `retryCount`.** | The key returns the original result for a repeated request. The reference is what support searches and what the biller receives. `retryCount` enforces "up to 3 re-queries". | FR-10, FR-13, FR-20 |
| **Every state change goes through `transitionTo()`**, and each change is saved as a StateChange (composition). | One method is the single place that refuses illegal transitions, such as Initiated → Completed. The StateChange list gives support the full history of a payment. | FR-11, FR-20 |
| **Payment stores its own `fee` and `total`.** | If an admin changes a fee while a payment is in progress, that payment keeps the fee it was quoted (US-24, scenario 3). | FR-16, FR-24 |
| **BillInquiry is separate from Payment.** | An inquiry shows the amount, fee and total but must not create a payment, for example when the meter number is not found (US-8). | FR-8 |
| **One FeeRule class with a `FeeType`** and fields for fixed, percentage, minimum and tiered fees. | The four fee rules in section 2.6 become data, not code, so an admin can change them without redeploying. In Phase 2 the calculation becomes the Strategy pattern. | FR-16, FR-24 |
| **Promotion → Biller,** with start and end dates. | The brief's promotion makes the fee zero for one chosen biller between configurable dates, which is exactly these two fields and one link. | FR-16 |
| **LimitPolicy per VerificationLevel.** | Basic and verified accounts have different daily limits (5,000 and 30,000 EGP). Upgrading a customer switches policy without changing code. | FR-2, FR-18 |
| **Biller ◆— BillerService,** each service with its `inputFields`. | A biller can offer several services, and each service lists what the customer must type (meter number, phone number). A disabled biller takes its services with it. | FR-6, FR-7 |
| **Notification with `status` and `attempts`.** | A failed SMS is retried 3 times and then marked undelivered. A notification is its own object, so its failure never touches the payment. | FR-22, FR-23 |
| **AuditRecord → User (actor),** with action, reason, old value and new value. | "Who, when and why" for every money movement and admin action, including the before and after of a fee change. | FR-25, NFR-4 |
| **Dashed arrows (..>) to FeeRule and LimitPolicy.** | Payment and BillInquiry use these rules to calculate or check, but do not own them. A dependency arrow says that. A solid association would wrongly suggest each payment keeps its own rule. | — |
| **Every money field is `Decimal`.** | Brief rule: exact decimal types, never floating point. | Section 2.6 |

#### What I deliberately left out

- **No repository, controller or design-pattern classes.** This is a domain diagram: it shows the business concepts, not the code structure. Patterns come in Phase 2.
- **No separate Commission class.** Commission is a ledger entry of type `Commission` credited to the agent's wallet, so it is already recorded and audited.
- **No fraud-rule or velocity class.** The velocity block is stored as `blockedUntil` on User. The chain of fraud checks is behaviour, designed in Phase 2.
- **No reconciliation classes.** The prompt asked for every Must requirement, and reconciliation (FR-26) is a Should. It will be added when that module is designed.

> **Why:** the prompt rule was "do not create a class unless you can state its single responsibility". Fewer classes make the diagram easier to check against the requirements.

#### The AI error I fixed

The AI's first version left FeeRule, LimitPolicy and the four enumerations with no relationship lines, so they looked like forgotten classes. I asked for dependency arrows only where a class uses another, with nothing else changed. I kept one extra arrow the AI added, BillInquiry → FeeRule, because the inquiry has to show the fee (FR-8). Prompt-log entries 7 and 8.

## Phase 2

### 2026-12-16 · Team documentation system

A documentation website that rebuilds itself from one Markdown file per team member.

- **One file per member in `docs/contributions/`.** Each person writes about their own work, so nobody edits someone else's notes and pull requests never conflict.
- **A shared template (`_TEMPLATE.md`).** Every note has the same structure (what, why, diagram, AI error fixed), which makes the site consistent and easy for the TA to read.
- **`@diagram <path>` instead of copying diagrams.** The site draws the diagram straight from `docs/design/`, so it can never drift from the real source file.
- **A build script plus a GitHub Action.** `scripts/build_site.py` turns the notes into one HTML page. The `Docs site` workflow runs it on every push and publishes the result from `main`, so the site is always current without anyone updating it by hand.
- **The generated page is not committed.** Only the sources are in Git, so there is one source of truth and no stale copy.



### 2026-12-17 · Payment Processing work plan

An ordered plan for the Payment Processing module, built around the Phase 2 grading.

- **Interfaces agreed before any code.** Payment Processing calls the wallet, fees, fraud checks, billers and notifications. Fixing those function names first lets all four of us build in parallel against fakes.
- **State machine and idempotency first, with TDD.** They protect the most marks: FR-10, FR-11, hard case 1, and the "failing test → code → cleanup" commit evidence the brief asks for.
- **A simple version written before each pattern.** The pattern note needs the "code before", so I write the naive version first, then refactor it into State (payment life cycle) and Command (re-queries of Unknown payments).
- **A cut list for running out of time.** The load test, refund endpoints (FR-27 is a Could) and the Command pattern go first; the state machine, idempotency and hard cases 1–3 are never cut.

### 2026-12-17 · Shared libraries for Phase 2

Pinned the libraries the team agreed on, so every module is built with the same tools.

- **`requirements.txt` (runtime, used by the Docker image):** FastAPI, SQLAlchemy 2 with psycopg 3, Alembic, pydantic-settings, httpx, pika (RabbitMQ) and APScheduler.
- **`requirements-dev.txt` (tests and tools):** pytest, pytest-cov, ruff, Locust, plus everything in `requirements.txt`. CI now installs from this file instead of its own list.
- **Exact versions (`==`).** Four people build modules at the same time; pinned versions mean code that works on one laptop works on the others and in CI.
- **Sync SQLAlchemy, real PostgreSQL in tests, RabbitMQ and APScheduler.** Sync code is simpler to write and explain at the discussion; row locks on PostgreSQL protect hard case 4; RabbitMQ is the broker for Notifications and Reconciliation; APScheduler runs the 1/5/15-minute re-queries without the weight of Celery.

> **AI vs. me:** Claude proposed the libraries and the reasons. I approved the list and shared it with the team to agree on.

### 2026-12-17 · Merged Alaa's database and fees work into my branch

Brought `main` (with Alaa's catalog, fees, notifications, database and migrations) into my branch before starting Payment Processing, so I build on the real shared code.

- **Combined the two requirements lists.** Alaa's list had no versions; mine was pinned. I kept the pins and added the packages her code needs: `python-dotenv` (used by `app/database.py`) and `httpx2` (needed by the FastAPI test client, in `requirements-dev.txt`). `pytest` moved to the dev file so the Docker image stays small.
- **Checked it works.** In a clean environment the pinned versions install together, and all 27 existing tests pass.

> **AI vs. me:** Claude resolved the merge conflicts and ran the checks. I asked for the update from `main` and review the result before pushing.
