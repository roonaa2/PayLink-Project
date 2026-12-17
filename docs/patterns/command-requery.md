# Pattern note: Command (background work on unclear payments)

Where: `app/payments/commands.py`. Serves FR-13 and hard case 2.

## Problem

Some payments need work later, without any customer request:

- an **Unknown** payment must be asked about after 1, 5 and 15 minutes;
- a payment **sent to the biller** whose callback never arrives must become Unknown.

One broken payment must not stop the others, and the waiting work must survive a restart.

## Code before

The first working version did everything in one function, with one copied loop per kind of work:

```python
async def run_due_commands(service: PaymentService) -> None:
    for reference in await run_in_threadpool(service.waiting_too_long):
        try:
            outcome = Outcome(PaymentStatus.UNKNOWN, "No callback from the biller")
            await run_in_threadpool(service.apply_outcome, reference, outcome)
            log.info("marked %s unknown", reference)
        except Exception:
            log.exception("could not mark %s unknown", reference)
    for reference in await run_in_threadpool(service.due_for_requery):
        try:
            await service.requery(reference)
            log.info("re-queried %s", reference)
        except Exception:
            log.exception("could not re-query %s", reference)
```

Each new kind of work would copy the loop, the error handling and the logging again.

## AI prompt and answer

Tool: Claude Code (Opus 5.5). The instruction was the task-list entry for this step:

> "Code before": a simple loop that re-queries. `RequeryCommand(payment_ref, attempt)` with `execute()`; delays 1, 5, 15 min from config.

The answer was a `PaymentCommand` base class with `execute()`, two commands, and one runner that handles errors and logging for all of them.

## Critique

- **Changed from the instruction:** the command has no `attempt` number. The count is stored on the payment (`retry_count`, `next_requery_at`), because a number kept only in memory would be lost in a restart.
- **Good:** the runner knows nothing about payments, so error handling is written and tested once.
- **Good:** new background work is one new class and one line in `due_commands()`.
- **Cost:** with only one kind of work, a plain function would be simpler. The second kind (the lost callback) is what makes the pattern worth it.
- **Found later:** the pattern does not stop two server processes from building the same command. The load test made this visible, so `requery()` now claims the payment in the database first.
- **Limit:** there is no undo, which some Command examples have. A payment is never undone; it moves on to Refunded.

## Final code

```python
class RequeryPayment(PaymentCommand):
    async def execute(self) -> None:
        await self.service.requery(self.reference)


async def run(commands: Iterable[PaymentCommand]) -> None:
    for command in commands:
        try:
            await command.execute()
            log.info("done: %s", command)
        except Exception:  # One broken payment must not stop the others.
            log.exception("failed: %s", command)
```

Proof: `tests/payments/test_requery.py` moves a fake clock forward 40 minutes and checks that the biller is asked exactly three times.
