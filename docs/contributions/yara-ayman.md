# Yara Ayman · DevOps, Containerisation & Biller Integration

## Phase 1

### First thing you delivered: User Stories US-1 to US-7

Defined the first seven user stories covering customer registration and verification upgrades, wallet balance and transaction history, wallet top-ups, ledger-backed balance computation, and biller management and catalog viewing.

- **One story per functional requirement (FR-1 to FR-7).** Followed the shared team template (`As / I like / So` and `Given / When / Then`) to keep each requirement traceable to the project brief and consistent with `docs/requirements.md`.
- **Available and held balances separated from the start (US-3, US-5).** US-3 distinguishes available funds from held funds, while US-5 requires every balance movement to be recorded as a ledger entry whose sum determines the wallet balance (FR-5, NFR-1, NFR-4).
- **Simulated top-up channels named explicitly (US-4).** Specified simulated card and agent cash top-ups within customer account limits, following ambiguity decision A-3 without requiring a real payment gateway in Phase 1.
- **Admin management separated from customer catalog viewing (US-6, US-7).** Disabling a biller removes it from customer selection and its forms while preserving its existing configuration.

> **Why:** Registration, wallet balances, the ledger and the biller catalog are foundational to the payment flows. Defining their requirements with clear, testable acceptance criteria reduces ambiguity in later modules.

### Docker and Containerisation

Files: `Dockerfile`, `docker-compose.yml`.

Created the Phase 1 Docker setup for the FastAPI backend and tested building and running the application in a container.

- **Python 3.12 slim base image.** Used a lightweight Python image to provide the required runtime while keeping the application image smaller.
- **Dependencies installed from `requirements.txt`.** Kept dependency installation separate from application source copying to benefit from Docker layer caching.
- **Port 8000 exposed.** Made the FastAPI application accessible through the mapped host port.
- **Docker Compose database configuration.** Used PostgreSQL 16 with a named `postgres_data` volume to persist database data across container restarts.

> **Why:** The goal was to make the application environment reproducible and allow teammates to build and run the backend without manually installing its runtime dependencies.

**Prompt-log reference:** Entry 9 (ChatGPT GPT-6). The Docker image was built successfully, the container started, and the FastAPI application was accessed through the mapped port.

### A diagram you own

File: `docs/design/use-case-diagram.md`.

Created and reviewed the PayLink Use Case Diagram, containing six actors outside the `PayLink System` boundary and 30 use cases covering FR-1 to FR-28.

@diagram docs/design/use-case-diagram.md

#### Why the diagram is this way

| Design choice | Why | Requirement |
|---|---|---|
| **Six actors outside the system boundary.** | Separates human roles (`Customer`, `Agent`, `Admin`, `Support Employee`) from external systems (`External Biller Systems`, `SMS / Push Notification Provider`). | FR-1 to FR-28 |
| **Mandatory payment operations use `<<include>>`.** | Service fee calculation, idempotency checks, fraud checks, holding wallet funds and submitting the payment to the biller are represented as mandatory parts of `Pay Bill`. | FR-9, FR-10, FR-12, FR-16, FR-19 |
| **Agent-assisted payment reuses `Pay Bill`.** | `Pay on Behalf of Customer` includes the existing payment flow instead of duplicating it. Agent commission is modeled separately as conditional behavior. | FR-15, FR-17 |
| **Notifications use `<<extend>>`.** | Notifications are associated with payment completion or failure rather than being modeled as mandatory behavior in every payment step. | FR-12, FR-22 |
| **Automatic hold release is separate from refunds.** | Releasing held funds after a failed payment is different from requesting a refund for a completed payment, which requires a support approval flow. | FR-12, FR-27 |
| **Reconciliation is divided into separate use cases.** | Receiving settlement files, generating reconciliation reports and reviewing differences represent distinct activities. | FR-26 |

#### The AI error I fixed

The initial AI-generated diagram contained 22 use cases and questionable relationships. It incorrectly made SMS and push notifications mandatory using `<<include>>`, introduced an unjustified relationship between `Request Refund` and `Approve Refund Request`, and did not clearly distinguish automatic release of held funds after payment failure from refunds for completed payments.

I reviewed the diagram against FR-1 to FR-28 and the payment lifecycle, corrected the relationships, separated the different failure and refund scenarios, and expanded the diagram to 30 use cases.

**Prompt-log reference:** Entry 10 (ChatGPT GPT-6).

## Phase 2

### Biller Integration Module

Files: `app/biller_integration/`

Implemented the Biller Integration module to connect PayLink with three external biller services: ElectroCo, AquaCo and TopUpNet. The module provides a common interface while keeping each provider's communication protocol and response handling separate.

- **Common Biller Adapter interface (`base.py`).** Defined shared asynchronous operations for bill inquiry, payment submission and payment status queries so Payment Processing can communicate with different billers through a consistent interface.
- **Adapter Pattern.** Implemented separate adapters for ElectroCo, AquaCo and TopUpNet, isolating their different communication protocols:
  - ElectroCo uses REST APIs with JSON requests and HMAC-SHA256 signatures.
  - AquaCo uses SOAP-style XML requests and XML responses.
  - TopUpNet uses REST APIs and asynchronous payment callbacks.
- **Factory Pattern (`factory.py`).** Implemented a registry-based `BillerFactory` to register and retrieve adapters by biller code, avoiding provider-specific selection logic in the consuming module.
- **Environment-based configuration.** Added `BillerIntegrationSettings.from_env()` to configure biller URLs, ElectroCo's signing secret, callback URL and request timeout without hardcoding deployment-specific values.
- **Explicit payment result states (`models.py`).** Used `Decimal` for monetary amounts and defined `COMPLETED`, `FAILED`, `ACCEPTED` and `UNKNOWN` payment statuses to distinguish immediate completion from asynchronous acceptance and uncertain outcomes.
- **Error handling (`errors.py`).** Introduced separate exceptions for rejected requests, timeouts, unavailable services and invalid provider responses.
- **Unknown payment retry policy (`retry_policy.py`).** Defined the assignment's fixed re-query schedule of 1, 5 and 15 minutes, while leaving retry scheduling and payment state changes to Payment Processing.

> **Why:** Each external biller has a different API contract and payment behavior. Isolating these differences behind a shared interface makes the integration easier to maintain and extend without coupling Payment Processing to individual providers.

### Mock Biller Services

Files: `mock_billers/app.py`, `mock_billers/Dockerfile`.

Implemented mock external biller endpoints to simulate the providers during local development and integration testing.

- **ElectroCo mock endpoints.** Simulated signed JSON inquiry, payment and payment-status requests.
- **AquaCo mock endpoints.** Simulated XML inquiry, payment and status operations, including payment rejection scenarios.
- **TopUpNet mock endpoints.** Simulated asynchronous top-up acceptance, final status updates and callback delivery.
- **Configurable delays and outcomes.** Added environment-based behavior to simulate delayed responses and different payment outcomes during testing.

> **Why:** Mock services allow the team to test the integration without depending on real external biller systems or credentials.

### TopUpNet Callback Handling

File: `app/biller_integration/callbacks.py`.

Implemented a callback endpoint for TopUpNet to receive asynchronous payment results and prevent duplicate callback processing.

- **Callback validation.** Validated the JSON body, event ID, payment reference and allowed statuses before processing.
- **Duplicate prevention.** Used a SQLite callback store with unique constraints on event IDs and payment references to prevent duplicate events and repeated terminal callbacks for the same payment.
- **Retry after handler failure.** Released the callback reservation if the payment handler fails, allowing the provider to retry instead of permanently losing the event.
- **Payment Processing separation.** Delegated payment status changes to an injected callback handler rather than directly modifying payment state inside the callback router.

> **Why:** Asynchronous providers may deliver duplicate callbacks or retry after temporary failures. Deduplication and controlled retry handling help prevent repeated processing while keeping payment state management separate.

### Docker Compose Integration

File: `docker-compose.yml`.

Extended the containerized environment to run the backend, PostgreSQL database, database migrations, mock billers and notification infrastructure together.

- **PostgreSQL 16.** Configured the database with persistent named storage.
- **Database migration service.** Added a separate `migrate` service running `alembic upgrade head` before the backend starts.
- **Mock biller service.** Added a dedicated container built from `mock_billers/Dockerfile` and configured the backend to communicate with it through service URLs.
- **Health checks and startup dependencies.** Configured database and mock biller health checks and made the backend wait for the database, migrations and mock services.
- **RabbitMQ and worker services.** Added RabbitMQ and a worker running `python -m app.notifications.worker` to the Compose environment.
- **Configurable environment variables.** Added settings for biller URLs, ElectroCo's secret, callback URL and the 10-second biller timeout.

> **Why:** A shared Compose environment makes it easier for team members to run the backend and its supporting services consistently, while health checks and startup dependencies reduce failures caused by services starting in the wrong order.

### Biller Integration Tests

Files: `tests/` (Biller Integration and callback tests).

Added asynchronous integration tests using `pytest`, `httpx` and FastAPI's ASGI transport to verify provider communication and callback behavior.

- **ElectroCo tests.** Covered inquiry, payment, status queries, timeout handling and rejection of non-positive payment amounts.
- **AquaCo tests.** Covered XML inquiry, successful payment, overpayment rejection and payment status queries.
- **TopUpNet tests.** Verified that an accepted top-up is represented as `ACCEPTED`, rather than incorrectly treated as immediately completed.
- **Callback tests.** Covered duplicate event handling, duplicate payment references, handler failure and successful retry, and callback endpoint behavior in the main application.

> **Why:** Provider-specific integration tests help verify that each adapter follows its own contract while returning consistent results to the rest of PayLink. Callback tests cover duplicate delivery and temporary processing failures.

#### The AI errors I fixed

Phase 1 AI-related corrections are documented in Prompt Log entries 9 and 10.

No separate Phase 2 AI-error prompt-log entry was included in the supplied prompt log, so no additional AI correction is claimed here.

## Phase 2 – Additional Work

*Add further contributions here as they are completed and verified.*