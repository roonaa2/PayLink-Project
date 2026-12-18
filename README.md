# PayLink

PayLink is a bill-payment and wallet backend. Customers pay utility bills (electricity, water, mobile top-up, internet) from a digital wallet, through a mobile app or through agents' terminals. This is our Year Work Project.

**Status:** Phase 1 (requirements, design, DevOps foundation)
 

 

## Repository structure

```
PayLink-Project/
├── app/                  # FastAPI application
├── tests/                # automated tests
├── docs/
│   ├── requirements.md   # requirements pack
│   ├── prompt-log.md     # AI prompt log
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
- [Prompt log](docs/prompt-log.md)
- **Documentation site:** each member writes `docs/contributions/<first-last>.md` (see `_TEMPLATE.md`). The site rebuilds on every push; get it from the `docs-site` branch or the latest *Docs site* run in the Actions tab. To build it locally: `pip install markdown`, then `python scripts/build_site.py`, then open `docs/site/index.html`.

## Getting Started

### Prerequisites

Make sure you have the following installed:

- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- Git

### Run with Docker Compose

1. Clone the repository:

   ```bash
   git clone https://github.com/roonaa2/PayLink-Project.git
   ```

2. Navigate to the project directory:

   ```bash
   cd PayLink-Project
   ```

3. Build and start the application and PostgreSQL database:

   ```bash
   docker compose up --build
   ```

4. Open the API in your browser:

   - API: http://localhost:8000
   - Interactive API documentation: http://localhost:8000/docs
   - Demo web page (register, top up, pay a bill, refunds): http://localhost:8000/app

### Run Tests

To run the automated tests locally:

1. Install Python 3.12.
2. Install the project dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Run the tests:

   ```bash
   pytest
   ```

### Stop the Containers

To stop the application and database:

```bash
docker compose down
```

To stop the containers and remove the database volume:

```bash
docker compose down -v
```

**Note:** The PostgreSQL database is started through Docker Compose. Database integration with the backend will be implemented in a later development phase.