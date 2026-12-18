# PayLink

PayLink is a bill-payment and wallet backend. Customers pay utility bills (electricity, water, mobile top-up, internet) from a digital wallet, through a mobile app or through agents' terminals. This is our Year Work Project.

**Status:** Phase 2 (working system: six modules, three mock billers, RabbitMQ, CI)
 

 

## Repository structure

```
PayLink-Project/
├── app/                  # FastAPI application, one folder per module
├── mock_billers/         # ElectroCo, AquaCo and TopUpNet mock servers
├── migrations/, alembic/ # database migrations (Alembic)
├── load_tests/           # Locust load test (NFR-3)
├── tests/                # automated tests
├── docs/
│   ├── requirements.md   # requirements pack
│   ├── prompt-log.md     # AI prompt log
│   ├── patterns/         # design pattern notes
│   ├── reports/          # load-test report
│   └── design/           # diagram source files (PlantUML / Mermaid)
├── .github/workflows/    # GitHub Actions CI
├── Dockerfile
├── docker-compose.yml
└── README.md
```

 

## How we work

- `main` is protected. Nobody pushes to it directly.
- Every change goes through a branch and a pull request.
- A teammate reviews and approves each PR before it is merged.
- When AI wrote more than half of a change, the commit message names the tool.
- Every substantial use of AI is recorded in `docs/prompt-log.md`.

## Documentation

- [Requirements](docs/requirements.md)
- [Design diagrams](docs/design/)
- [Architecture decision records (ADRs)](docs/adr/)
- [Prompt log](docs/prompt-log.md)
- **Documentation site:** each member writes `docs/contributions/<first-last>.md` (see `_TEMPLATE.md`). The site rebuilds on every push; get it from the `docs-site` branch or the latest *Docs site* run in the Actions tab. To build it locally: `pip install markdown`, then `python scripts/build_site.py`, then open `docs/site/index.html`.

## Getting Started

You only need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (running) and Git.

### Run the whole system: two commands

```bash
git clone https://github.com/roonaa2/PayLink-Project.git && cd PayLink-Project
docker compose up --build --wait
```

The second command builds and starts everything and returns when it is healthy, after about 1–2 minutes the first time:

| Service | What it is |
|---|---|
| `backend` | the PayLink API on port 8000 |
| `db` | PostgreSQL 16 |
| `migrate` | creates the tables, then stops (this is normal) |
| `mock-billers` | ElectroCo, AquaCo and TopUpNet on port 9000 |
| `rabbitmq` | the message broker |
| `worker` | sends SMS and push notifications from RabbitMQ |
| `reconciliation-worker` | checks the billers' settlement files from RabbitMQ |

### Try it

1. Open the demo page: **http://localhost:8000/app**
2. Click **Add the 3 demo billers**. The database starts empty, so do this once after each fresh start.
3. Register a customer, top up the wallet, then pay a bill. The page also shows:
   - a repeated request (hard case 1);
   - an AquaCo refusal above 120 EGP (hard case 3);
   - payments at an agent's shop (40% commission);
   - refunds and the wallet ledger.

Other addresses:

- API documentation (Swagger, every endpoint): http://localhost:8000/docs
- Health check: http://localhost:8000/health
- RabbitMQ: port 5672 (no web page)

Without the web page, billers can be added through the API:

```bash
curl -X POST http://localhost:8000/billers -H "Content-Type: application/json" -d '{"code":"ELECTROCO","name":"ElectroCo","category":"electricity","min_amount":"5.00","max_amount":"10000.00","fields":["account"]}'
```

### Stop it

```bash
docker compose down      # stop, keep the data
docker compose down -v   # stop and delete the database (the next start is empty)
```

### Rollback a deployment

If a new commit on `main` fails health checks or introduces a regression after deploying:

1. Find the last healthy commit or tag (for example `git log --oneline -n 5`).
2. Check out that revision and rebuild/restart the stack without removing the `postgres_data` volume:

```bash
git checkout <last-good-commit-or-tag>
docker compose up -d --build --wait
curl -fsS http://localhost:8000/health
```

3. If the failed release applied a breaking database migration, revert one Alembic revision before starting the older version:

```bash
docker compose run --rm migrate alembic downgrade -1
```

### Run the tests

With Python 3.12:

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest
```

Most tests run without a database. To also run the PostgreSQL tests (the real wallet, hard case 4, reconciliation), point them to any PostgreSQL 16 server:

```bash
PAYLINK_TEST_DATABASE_URL=postgresql+psycopg://postgres:test@localhost:55432/postgres pytest --cov=app
```

### Load test (NFR-3)

See [docs/reports/load-test.md](docs/reports/load-test.md).
