# Load test: payments per second (NFR-3)

**Target:** 100 payments per second for 1 minute against the mock billers.
**Result:** not reached on one laptop. The best run was **62 payments per second**, with no lost and no double payments.

## Results (17 December 2026)

| Server processes | Payments/s | Payments in 60 s | Median time | 95% under | Ended Unknown |
|---|---|---|---|---|---|
| 1 | 38 | 2,314 | 2.1 s | 6.0 s | 5 (0.22%) |
| 4 | **62** | 3,728 | 1.4 s | 2.9 s | 1 (0.03%) |

After each run the database was checked: every payment was either Completed or Unknown, and no payment was completed twice. The Unknown ones waited more than 10 seconds for the biller, so their money stayed held for a re-query, as designed.

## Setup

- One laptop with 4 CPU cores, running **everything**: the load generator, the mock billers, the backend, PostgreSQL 16 and RabbitMQ.
- Locust with 100 customers, each starting one ElectroCo payment per second: `load_tests/pay_bills.py`.
- The wallet was the temporary in-memory stand-in. On 18 December the real wallet (Arwa's ledger) was connected, which adds database work, so these numbers must be measured again. The script now registers and tops up a real customer first, and pays 50 EGP so 60 payments a minute stay under the daily limit.

## Why it is slower than the target

- **The limit is processor time, not waiting.** Without HTTP, one payment costs about 13 ms of CPU in Python. One process uses one core, so it cannot pass about 75 payments per second even before HTTP is added.
- **More processes help:** 4 processes gave 63% more. They did not give 4 times more, most likely because the 4 cores were shared with the load generator, the database and the mock billers.

## What the test changed

With several processes, two of them could re-query the same Unknown payment together and waste its three tries. A process now claims the payment first (`_claim_requery` in `app/payments/service.py`), and a test covers it.

## How to reach 100 per second

1. Run the load generator on another machine, so it does not take CPU from the server.
2. Run more backend processes or containers (`WEB_CONCURRENCY=4` or more). The real wallet keeps its balances in PostgreSQL, so this is now safe.

## Run it again

```
docker compose up -d --build
alembic upgrade head
locust -f load_tests/pay_bills.py --headless -u 100 -r 100 -t 60s --stop-timeout 20 -H http://localhost:8000
```

`alembic` needs `DATABASE_URL` to point to the database, and the ElectroCo biller must first be added with `POST /billers`. Start the backend with `PAYLINK_VELOCITY_PAYMENT_THRESHOLD=100000`: each test customer pays once a second, and the real velocity rule would block it after 5 payments.
