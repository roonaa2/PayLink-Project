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
