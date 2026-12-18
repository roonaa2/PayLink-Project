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

### 2026-12-17 · Payment Processing module

The part of PayLink that runs a payment from start to finish. It does not keep money or talk to billers itself: it calls the other modules in the right order and records what happened. Code: `app/payments/`. Tests: `tests/payments/`.

#### How one payment runs

```mermaid
sequenceDiagram
    participant C as Customer
    participant P as Payment Processing
    participant W as Wallet
    participant B as Biller
    participant N as Notifications
    C->>P: POST /payments + Idempotency-Key
    P->>P: key used before? return that payment
    P->>W: hold amount + fee
    Note over P,W: saved as SENT_TO_BILLER before the biller is called
    P->>B: pay (10 s limit)
    alt biller confirms
        P->>W: capture the hold
        P->>N: completed
    else biller refuses
        P->>W: release the hold
        P->>N: failed, with the reason
    else no answer
        Note over P: UNKNOWN, money stays held
        P->>B: ask again after 1, 5 and 15 minutes
    end
```

#### What each file does

| File | Job |
|---|---|
| `states.py` | The life cycle: which moves are allowed (State pattern) |
| `models.py` | Tables `payments`, `state_changes`, `refund_requests` |
| `service.py` | The steps: inquiry, pay, re-query, search |
| `commands.py` | Background work on unclear payments (Command pattern) |
| `refunds.py` | The customer asks for a refund, support decides |
| `router.py` | The six REST endpoints |
| `ports.py` | What this module needs from the wallet, accounts, catalog and fees |
| `integrations.py` | The only file that touches the other modules' code |
| `stand_ins.py` | A pretend wallet, until the real one was on `main` (removed on 18 December) |

#### Why it is built this way

| Decision | Why | Requirement |
|---|---|---|
| **Hold the money before calling the biller** | Otherwise the customer could spend it elsewhere while the biller is being paid | FR-12 |
| **Each state is a class that refuses everything by default** | A forgotten rule then means "not allowed", the safe mistake for money. See `docs/patterns/state-payment-life-cycle.md` | FR-11 |
| **Only a clear refusal means Failed** | A timeout or lost connection does not prove that the biller was not paid, so it becomes Unknown and the money stays held | FR-13, hard case 2 |
| **If the biller refuses our re-query, the payment stays Unknown** | Refusing a question is not refusing a payment. Guessing could refund a paid bill | FR-13 |
| **The idempotency key is UNIQUE in the database** | Checking first is not enough: two requests can check at the same moment. The database lets only one be saved | FR-10, hard case 1 |
| **Same key with a different amount or customer is refused (409)** | It is a mistake in the app, and it must not show one customer another customer's payment | FR-10 |
| **The state and the money change in one transaction** | If one part fails, both are undone, so they never disagree | FR-11, FR-12 |
| **No transaction is open while the biller is answering** | A 10-second biller would keep a database connection busy for 10 seconds | NFR-3 |
| **The next re-query time is saved in the database** | A timer in memory would be lost in a restart | FR-13 |
| **A server process claims a payment before re-querying it** | With several processes, two could ask at once and waste the three tries | FR-13, NFR-3 |
| **A payment with no callback for 5 minutes becomes Unknown** | Otherwise a lost callback, or a crash in the middle, would hold the money forever | FR-13, FR-14 |
| **Notifications are sent after the payment is saved, from another thread** | A broken SMS or broker can never break or slow a payment | Hard case 5 |
| **The other modules are behind interfaces (`ports.py`)** | I could build and test before the wallet was ready. Connecting it changes one file | Maintainability |
| **A refunded payment stays Completed** | The brief makes Completed final, so the refund request has its own status | FR-27 |
| **An approved refund returns the amount, not the fee** | FR-27 says "the amount is credited". PayLink did do the work the fee pays for | FR-27 |

#### What is different from the Phase 1 design

- **One `account_ref` column instead of the `payment_inputs` table.** Every biller adapter takes exactly one customer reference.
- **No `allowed_transitions` table.** The rules are in the state classes, so there is one place to change them, and the tests check all 56 state and action pairs.
- **`biller_code` instead of a foreign key to the catalog.** Each module owns its own tables.

#### How it was tested

- **TDD for three features:** the life cycle, idempotency and re-queries each began with a failing test, then simple code, then a refactoring with the same tests.
- **Hard cases:** 1 and idempotency in `test_idempotency.py`, 2 and 3 in `test_pay_flow.py`, re-queries in `test_requery.py`.
- **On PostgreSQL too.** SQLite handles simultaneous requests differently, so the two tests about simultaneous work run only when `TEST_DATABASE_URL` points to a PostgreSQL database.
- **With the real mock billers:** 20 identical requests gave one payment; a 12-second ElectroCo became Unknown after 10.1 seconds and Completed after the re-query; AquaCo refused a payment above the bill and the money came back; TopUpNet completed through its callback.

#### Load test (NFR-3)

The target of 100 payments per second was **not reached** on one laptop: 38 with one server process and 62 with four, with no lost or double payments. The limit is processor time, and the laptop was also running the load generator, the database and the billers. Full numbers and next steps: `docs/reports/load-test.md`.

#### Not finished

- ~~The wallet, limits and phone numbers are stand-ins until the Accounts module is on `main`.~~ Done on 18 December, see below.
- The endpoints have no login or role check yet, so anyone can decide a refund.
- The agent's commission is not credited yet.

> **AI vs. me:** Claude Code wrote the code, the tests and this text, working from my task list: the patterns, the hard cases, the interfaces and the order of work. It also found and fixed an error in its own first idempotency version, which charged twice when identical requests arrived together (prompt log, entry 24).

### 2026-12-18 · Merged Accounts and Wallet, fixed the site

- **Database migrations had two ends.** Arwa's migrations and my payment tables both followed the catalog migration, so `alembic upgrade head` would have stopped with an error. My migration now runs after Arwa's last one. That was safe because it had not run on any shared database yet.
- **Prompt-log numbers clashed.** Arwa's entries reached `main` first and kept 13 to 15; mine became 16 and 17.
- **Arwa's section looked like part of mine on the site.** Her file has no title line, so her notes appeared under my name. The site builder now adds the member's name when a file has no title. I did not edit her file, because each member edits only their own.

> **AI vs. me:** I noticed the site bug and asked for the merge. Claude found the two migration ends, resolved the conflicts and fixed the builder.

### 2026-12-18 · Payments now use the real wallet

My payments used a pretend wallet kept in memory. Arwa's Accounts and Wallet module is now on `main`, so I connected it. A payment now really takes money from the customer's ledger, and her limits, blocking and velocity rule really apply.

```mermaid
flowchart LR
    S[PaymentService] -->|customer id| W[LedgerWallet<br>my adapter]
    W -->|wallet id| A[Arwa's WalletService]
    A -->|InsufficientFunds,<br>LimitExceeded,<br>AccountBlocked| W
    W -->|HoldRefused + reason| S
    S -->|REJECTED with the reason| P[(payments)]
```

#### What changed

| File | Change |
|---|---|
| `app/payments/integrations.py` | New `LedgerWallet` and `DatabaseAccounts` classes, and `connect_modules`, which the app now uses |
| `app/payments/ports.py` | New `HoldRefused(reason)`. `InsufficientFunds` is now one kind of it |
| `app/payments/service.py` | Rejects a payment with the wallet's own reason, not always "Insufficient funds" |
| `app/payments/stand_ins.py` | Deleted |
| `tests/payments/test_real_wallet.py`, `conftest.py` | 9 new tests that use the real ledger in PostgreSQL |
| `load_tests/pay_bills.py`, `docs/reports/load-test.md` | Each test customer registers and tops up first |

#### Why it is built this way

| Decision | Why | Requirement |
|---|---|---|
| **A small adapter, not changes to Arwa's code** | Her service uses wallet ids and her own errors; mine uses customer ids. The adapter translates, so neither module had to change. This is what `ports.py` was for: only `integrations.py` changed in the module | Maintainability, FR-12 |
| **The wallet gives the reason** | Her `hold_funds` already checks blocking, velocity, limits and money, under a lock on the wallet row. Asking again before the hold would repeat the same queries without the lock, so `DatabaseAccounts.refusal_reason` now returns nothing | FR-5, FR-6, FR-7 |
| **The hold and the payment share one transaction** | The adapter never commits. If the hold fails, the payment is saved as REJECTED in the same commit, so a velocity block made by her code is saved with it | FR-7 |
| **A refund credits the bill amount, not the fee** | Her `refund()` gives back amount + fee. I kept my earlier decision (FR-27, "the amount is credited") and used her `credit(..., "REFUND", payment_id)`. Because it has the payment id, a second click credits nothing | FR-27 |
| **The load test registers real customers** | The real wallet refuses unknown customers. Each test customer pays once a second, which breaks the velocity rule, so the test server runs with a higher limit (an environment variable, not a code change) | NFR-3 |

#### How it was tested

- **9 new tests on PostgreSQL with the real ledger:** paid (HOLD then CAPTURE), refused by AquaCo-style biller (HOLD then RELEASE, hard case 3), not enough money, no wallet, blocked customer, daily limit, the 6th payment in a minute (rejected and the block is kept), **hard case 4** (two payments at once, money for one: one COMPLETED, one REJECTED, never negative), and refund (350 back, not 352.50).
- **The whole suite:** 196 passed on PostgreSQL. Ruff passed.
- **The real app:** a fresh database migrated from zero, then register, top up 1,000, pay 350 (balance 647.50), AquaCo refusal (balance unchanged), 900 rejected for money, a stranger rejected for no wallet, refund approved (balance 997.50). The ledger rows matched.
- **The load-test script** ran for 15 seconds with 10 customers: 140 payments, all COMPLETED. The full 100-per-second test must be measured again, because the real wallet adds database work.

#### Still open

- **For Arwa:** her ledger has a TODO to add a foreign key from `ledger_entries.payment_id` to `payments.id`. The table now exists.
- **For the team:** PayLink's fee is taken from the customer, but it is not yet credited to the company fee wallet, and the agent's 40% commission is not credited either.
- **Refund amount:** Arwa's `refund()` and my refund disagree about the fee. We should agree on one rule.

> **AI vs. me:** I said yes to connecting the real wallet. Claude Code read Arwa's interface, wrote the tests first, then the adapter, and ran everything on a temporary PostgreSQL. Its first adapter found a velocity block by searching for a word in Arwa's error message; that was fragile, so it now passes her reason on (prompt log, entry 26). Keeping the refund as "amount only" follows the decision I made on 17 December.

### 2026-12-18 · First full run with Docker Compose

I ran `docker compose up --build` for the first time. All six containers started, but every request failed with "relation does not exist": **no tables had been created.** There were two reasons:

| Problem | Fix | File |
|---|---|---|
| The image copied `migrations/` but not `alembic/`, where Arwa's migrations are | Copy `alembic/` too | `Dockerfile` |
| `path_separator = os` splits the folder list on `;` on Windows but on `:` on Linux, so inside the container Alembic saw one folder that does not exist and found no migrations at all | `path_separator = ;`, the same on every system | `alembic.ini` |

After the fix, all 7 migrations ran, and inside Docker: register, top up 1,000, pay ElectroCo 350 (COMPLETED, balance 647.50), AquaCo 500 (refused, REFUNDED, balance unchanged), and the SMS worker received both events through RabbitMQ, including the refusal reason.

Why this matters: it worked on our Windows laptops and failed only on Linux, which is what Docker and the CI pipeline use. Running the full stack is the only way to find this kind of mistake.

> **AI vs. me:** I asked Claude to run Docker Compose. Claude found both causes from the logs and made the two one-line fixes. The `Dockerfile` and `alembic.ini` belong to Yara's and Arwa's work, so I will tell them.

### 2026-12-18 · A simple demo web page

The brief says: "UI: a simple web page or a command-line client is enough. Marks are for the backend." Nobody had made one, so I added a single page at **http://localhost:8000/app**.

#### What it shows

| Part of the page | Endpoints it calls | Module |
|---|---|---|
| 1. Billers, and a button to add the three mock billers | `GET /billers`, `POST /billers` | Catalog |
| 2. Register a customer, top up, see available and held money | `POST /users/register`, `POST /wallets/{id}/top-up`, `GET /wallets/{id}` | Accounts and Wallet |
| 3. Check a bill and its fee, pay, and send the same request again | `POST /payments/inquiry`, `POST /payments` | Payment Processing, Fees |
| 4. The customer's payments, refund request and decision | `GET /payments?customer_id=`, refund endpoints | Payment Processing |
| 5. The wallet ledger | `GET /wallets/{id}/transactions` | Accounts and Wallet |
| A log of every API call and its answer | all of the above | |

#### Why it is built this way

| Decision | Why |
|---|---|
| **One HTML file with plain JavaScript, no framework** | Marks are for the backend. There is nothing new to install or learn, and anyone in the team can explain it |
| **No business logic in the page** | Every rule stays in the backend. The page only calls endpoints that already exist and are tested |
| **The page shows every API call** | In the demo video it shows the backend working, not just buttons |
| **"Send the same request again" button** | Shows hard case 1 live: the same Idempotency-Key returns the same payment, with no second charge |
| **A payment in progress is refreshed every 2 seconds** | Shows the asynchronous flow: TopUpNet's callback moves the payment to Completed without a reload |
| **Served by the backend at `/app`, hidden from `/docs`** | No extra container or server. It is not part of the API, so it is not listed with the endpoints |
| **Server data is shown as text, never as HTML** | So data from the server cannot run code in the page |

Tested in Docker: billers, register, top-up, inquiry, the same payment sent twice (one payment), the TopUpNet callback (Completed after about 2 minutes, the mock's delay) and the ledger. `tests/test_ui.py` checks that the page is served and kept out of the API docs.

> **AI vs. me:** I found the UI line in the brief and asked for a simple page to show the backend. Claude Code wrote the page, the route and the test, and checked every call against the running containers.


### 2026-12-18 · Full test of the whole system

Everything was tested the way CI does it, and then over real HTTP in Docker.

| Check | Result |
|---|---|
| Compile, Ruff | Passed |
| All tests on PostgreSQL, with coverage | **199 passed**, coverage **91%** (CI needs 70%) |
| Migrations on an empty database | All 7 ran; `alembic check` found no difference between the tables and the code; downgrade and upgrade again both work; 13 tables |
| `docker compose up --build --wait` from zero | All six containers healthy; `/health`, `/docs` and `/app` answer; **22 REST endpoints** in OpenAPI |
| Over HTTP in Docker | Normal payment; **hard case 1** (same request twice gives one payment); **3** (AquaCo refusal, money back, SMS with the reason); **4** (two payments at once, one rejected, never negative); **5** (broker stopped, the payment still completes); **6** (TopUpNet callback sent twice, completed once, the second logged); refund; the ledger and the SMS worker |

Every hard case 1 to 8 has an automated test (2, 7 and 8 are tested in code, not over HTTP).

#### Two things the test found and I fixed

| Problem | Fix | Why |
|---|---|---|
| CI skipped my 2 PostgreSQL tests (10 identical requests at once; two servers re-querying together), because they looked for a setting CI does not set | They now also use CI's `PAYLINK_TEST_DATABASE_URL` | Hard case 1 under real concurrency is now checked on every push |
| A message published while RabbitMQ was restarting was lost: the publisher tried twice at once and gave up | It now waits 1, 3 and 10 seconds between tries, in its own thread, and logs an error if the broker is still down | A short broker restart no longer loses a customer's SMS, and a payment never waits for it. New test: `tests/payments/test_publisher.py` (written first, failing, then the fix) |

> **AI vs. me:** I asked to test everything. Claude Code ran the checks, noticed the missing SMS messages in the worker log, found the cause and fixed both problems test-first.

### 2026-12-18 · Merged Alaa's and Yara's latest work, tested again

- **Conflicts:** `app/main.py` (both sides added routers; kept both) and the prompt log (numbers clashed; my entries 16, 17 and 18 became **24, 25 and 26**, after Yara's 19 to 23). The "AI was wrong" list on `main` had entries 1 to 12 twice; one copy was removed.
- **Two migration heads, already on `main`:** Alaa's notification log and Arwa's fee wallet both followed the catalog migration, so `alembic upgrade head` failed on `main` itself. My payment migration, not yet on `main`, now follows **both**, which joins them into one line again. Only my own migration file changed.
- **Results after the merge:** 212 tests passed (coverage 91%); 8 migrations from zero, no drift, 14 tables; Docker from zero healthy with **27 REST endpoints**; hard cases 1, 3, 4, 5 and 6 passed over HTTP.
- **Found:** the SMS worker crashes on the first real payment. Alaa's new `notification_log.payment_id` is an integer, but payments send their reference (`PL-...`), which is text. Her tests use SQLite, which does not check column types, so they passed. Fixed the same day, see the next entry.

> **AI vs. me:** I asked to pull `main` and test again. Claude Code merged without committing, resolved the conflicts, fixed the migration heads in my own file and found the worker bug in the full Docker test.

### 2026-12-18 · Fixed the SMS worker after the merge (in Alaa's module, with her agreement through me)

The full Docker test after the merge showed that **no SMS were sent**. Two problems:

| Problem | Fix | Files |
|---|---|---|
| `notification_log.payment_id` was an integer, but payments send their reference (`PL-...`), which is text. PostgreSQL refused the row, the worker crashed, and then read the same message again and again | `payment_id` is now text (40 characters) in the model, the event and the `GET /notifications` filter, with a new migration. Alaa's SQLite tests now use `"PL-7"` like real payments | `app/notifications/models.py`, `service.py`, `router.py`, `migrations/versions/d18bccbdc280_…py`, `tests/test_notification_log.py`, `test_notifications.py`, `test_broker.py` |
| If saving the log failed for any reason, the whole worker stopped | The worker logs the error and goes on: the SMS was already sent, only its record is missing | `app/notifications/worker.py` |
| The merge removed `restart: on-failure` from the worker, so after a RabbitMQ restart it stayed down | Put back | `docker-compose.yml` |

**Test first:** `tests/test_notification_log_postgres.py` runs on PostgreSQL, because SQLite does not check column types. It failed with the same error as Docker, then passed after the fix.

**Results:** 214 tests passed (coverage 92%); 9 migrations, one head, no drift, downgrade and upgrade both work. In Docker from zero: all six SMS of the scenario were sent and logged, including the one for a payment made while RabbitMQ was stopped, and the worker restarted by itself.

> **AI vs. me:** I decided that I would fix it and tell Alaa. Claude Code wrote the failing test, the fix and the migration, and found the missing restart rule in the Docker test.

### 2026-12-18 · Finished the missing code: commission, fee income, reconciliation, load test

The brief asks Payment Processing to run every step of section 2.2. Four steps were still missing in the code.

| What | How | Requirement |
|---|---|---|
| **Agent commission** | A payment can carry `agent_id`. When it completes, 40% of the fee (Alaa's `commission()`, rate from config) is credited to the agent's wallet as COMMISSION. An agent id that is not an agent is Rejected. `POST /agents/register` creates a shop with a wallet | 2.2 step 7, 2.6, FR-17 |
| **PayLink fee income** | The rest of the fee is credited to PayLink's own wallet (Arwa's seeded company wallet) as FEE. It happens in the **same transaction** as the capture, so a fee is never counted without the payment, or the other way round | 2.2 step 7 |
| **Reconciliation with real payments** | `POST /reconciliation/settlements` saves the biller's file and puts it on a RabbitMQ queue. A new `reconciliation-worker` container reads our real payments for that day, settles **Unknown** payments (in the file → Completed; not in the file → Failed and the held money returned), and reports missing payments, wrong amounts and payments we refunded but the biller says were paid (hard case 7). `GET /reconciliation/reports/{id}` shows the result; `GET /reconciliation/daily-totals?day=` uses real payments | 2.5 (Unknown → Completed or Failed), FR-11, FR-28, Phase 2 item 4, hard case 7 |
| **Load test again** | With the real wallet: 35 payments per second, 0 failures, no double charge (`docs/reports/load-test.md`) | NFR-3 |

**Why these choices:**
- The worker runs in its **own container**, so a large settlement file never slows down payments. If RabbitMQ is down, the API answers 503 and marks the report FAILED, so a file is never silently lost.
- The worker is safe to run twice on the same file: it only touches PENDING reports, and `settle_unknown` only changes payments that are still Unknown.
- Settling Unknown from the settlement file is not the "automatic refund" the brief forbids. The file is the biller's own statement of what it was paid.
- Payment Processing still talks to other modules only through `ports.py` and `integrations.py`: `Wallet.share_fee`, `Accounts.is_agent` and `Fees.commission_on` are new.

**Files in other members' modules (they should review):**
- **Arwa:** `credit` now accepts the FEE entry type (`app/accounts_wallet/service.py`), and there is a new agent registration endpoint and schemas (`router.py`, `schemas.py`).
- **Alaa:** `app/reconciliation/` has a new `models.py`, `runner.py`, `broker.py`, `worker.py` and three new endpoints. Her old endpoints and tests are unchanged.

**Tests:**
- 4 fake-wallet tests and 2 real-ledger tests for commission and fee income;
- 3 PostgreSQL tests for reconciliation;
- 5 API tests for the settlement endpoints;
- 2 tests for agent registration;
- 1 test for a slow RabbitMQ restart.

The publisher now waits up to about 100 s, because in Docker one SMS was lost when RabbitMQ took longer than 14 s to restart.

**Migrations:**
- `5b7e2a91c4d0` adds `payments.agent_id`;
- `7f3c9d2e8a15` adds `reconciliation_reports`.

**Results:**
- 231 tests on PostgreSQL, coverage 91%;
- one migration head, no drift, downgrade and upgrade both work;
- Docker from zero: 31 REST endpoints, the agent got 1.00 and PayLink 1.50 of a 2.50 fee, two Unknown payments were settled through the broker, and hard cases 1, 3, 4, 5 and 6 still pass.

> **AI vs. me:** I asked to finish everything missing in the code, after checking in the brief that fee income, commission and reconciliation through the broker are required. Claude Code wrote the tests first, then the code. It first added a duplicate fee-wallet migration, then removed it after finding Arwa's. I decided that the settlement file counts as the biller's confirmation for Unknown payments, and that these changes stay uncommitted until I review them.

### 2026-12-18 · Cleaned up the team prompt log

The prompt log had grown messy after several merges:
- a blank line split the table, so entries 12 to 32 did not show as a table;
- entry 12 appeared twice;
- Alaa and Arwa both used the numbers 13, 14 and 15;
- names were written in different ways.

**What changed:**
- There are now two tables, Phase 1 and Phase 2.
- The duplicate was removed.
- Arwa's three entries are now **33, 34 and 35**. Her own text was updated too: "re-prompted (entry 15)" now says entry 35.
- Names are written the same way everywhere.
- The "AI was wrong" list is now a table with the author. Alaa's entries 13, 14, 17 and 18 were added, because they were missing.

No entry text was lost; a script checked this. Every other number stayed the same, because the contribution pages refer to them.

> **AI vs. me:** I asked for the file to be organised. Claude Code suggested keeping the old numbers rather than sorting everything by date, so that no other member's page breaks.

### 2026-12-18 · My pattern critiques, and a README that runs the system

- **Pattern notes:** I rewrote the critiques in `docs/patterns/state-payment-life-cycle.md` and `docs/patterns/command-requery.md` as my own review, in first person. Each says what I did not accept from my own prompt (`transition_to` in State, `attempt` in Command), what the pattern gives, what it costs, and what it does **not** solve: the money is kept safe by the database transaction and the row lock, not by the pattern. They also mention reconciliation, which now uses the same state moves. *Brief Phase 2 item 3.*
- **README:** the system now runs with two commands (`git clone … && cd PayLink-Project`, then `docker compose up --build --wait`). The README lists the seven services, says to open `/app` and click **Add the 3 demo billers** (the database starts empty), shows a `curl` alternative, and explains how to run the PostgreSQL tests. The old Phase 1 note "database integration will be implemented later" was removed. *Brief Phase 2 item 8.*

> **AI vs. me:** Claude Code drafted both texts from the decisions I made during the project. I must read them and be able to explain every point in the discussion; I can change any sentence that does not sound like me.
