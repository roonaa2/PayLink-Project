# Load test: payments per second (NFR-3)

**Target:** 100 payments per second for 1 minute against the mock billers.
**Result:** not reached on one laptop. With the real wallet (final system, 18 December) it was **35 payments per second**, with no failed, lost or double payments. The earlier 62 per second was measured with a temporary in-memory wallet.

## Final result (18 December 2026, real wallet, everything in Docker)

| Server processes | Payments/s | Payments in 60 s | Median time | 95% under | Failed | Ended Unknown |
|---|---|---|---|---|---|---|
| 4 | **35** | 2,131 | 2.6 s | 4.3 s | 0 | 0 |

Checked in the database after the run:

- 2,131 payments, all Completed.
- Exactly one HOLD, one CAPTURE and one FEE ledger entry per payment: nobody was charged twice.
- Held money left over: 0.00 EGP.
- PayLink fee income: 5,327.50 EGP = 2,131 × 2.50, so fee income is credited under load too.

Each payment now does more database work than on 17 December: the wallet row lock, the velocity and daily-limit checks, and the HOLD, CAPTURE and FEE ledger entries. That is why it is slower than the earlier run. The money is correct, which matters more than speed.

## Earlier results (17 December 2026, in-memory wallet stand-in)

| Server processes | Payments/s | Payments in 60 s | Median time | 95% under | Ended Unknown |
|---|---|---|---|---|---|
| 1 | 38 | 2,314 | 2.1 s | 6.0 s | 5 (0.22%) |
| 4 | **62** | 3,728 | 1.4 s | 2.9 s | 1 (0.03%) |

After each run the database was checked: every payment was either Completed or Unknown, and no payment was completed twice. The Unknown ones waited more than 10 seconds for the biller, so their money stayed held for a re-query, as designed.

## Setup

- One laptop with 4 CPU cores, running **everything**: the load generator, the mock billers, the backend, PostgreSQL 16 and RabbitMQ.
- Locust with 100 customers, each starting one ElectroCo payment per second: `load_tests/pay_bills.py`.
- 18 December: Arwa's real wallet (PostgreSQL ledger). Each test customer registers and tops up first, and pays 50 EGP, so 60 payments a minute stay under the daily limit. 17 December: a temporary in-memory wallet.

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
PAYLINK_VELOCITY_PAYMENT_THRESHOLD=100000 WEB_CONCURRENCY=4 docker compose up -d --build --wait
curl -X POST http://localhost:8000/billers -H "Content-Type: application/json" -d '{"code":"ELECTROCO","name":"ElectroCo","category":"electricity","min_amount":"5.00","max_amount":"10000.00","fields":["meter"]}'
locust -f load_tests/pay_bills.py --headless -u 100 -r 100 -t 60s --stop-timeout 20 -H http://localhost:8000
```

The migrations run by themselves (the `migrate` service). `PAYLINK_VELOCITY_PAYMENT_THRESHOLD=100000` is for this test only: each test customer pays once a second, and the real rule (5 a minute) would block it. `WEB_CONCURRENCY` is the number of server processes. Afterwards, run `docker compose up -d` without them to go back to the real rules.
