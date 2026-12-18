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

## My critique (Asmaa Farouq)

**What I did not accept.** My instruction said `RequeryCommand(payment_ref, attempt)`. I removed `attempt`: if the number of tries lives only in memory, a server restart forgets it and the biller is asked again from the start. The count is stored on the payment instead (`retry_count`, `next_requery_at`), so it survives a restart.

**What I like.**
- The runner knows nothing about payments. The rules "log it" and "one broken payment must not stop the others" are written and tested once, not in every loop.
- Adding background work is one small class and one line in `due_commands()`. The second command, for a lost TopUpNet callback, was added exactly like that.

**What it costs.** With only one kind of work, a plain loop is easier to read, and the pattern would be too much. It became worth it with the second command. I would not add a third class only to show the pattern.

**What the pattern did not solve.** The load test ran four server processes, and two of them could build the same command for the same payment and use up its three tries together. The Command pattern does not prevent this. The fix is in the database: `requery()` first claims the payment with a row lock. A pattern organises code; it does not make it safe when several processes run at once.

**What I left out on purpose.** Many Command examples have `undo()`. A payment is never undone, it moves forward (Failed → Refunded), so `undo()` would be wrong here.

**After the three tries.** The command stops asking. Today reconciliation settles the payment from the biller's settlement file. That decision is outside the command, which keeps the command small.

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
