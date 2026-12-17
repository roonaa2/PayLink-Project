# Pattern note: State (payment life cycle)

Where: `app/payments/states.py`, used by `Payment` in `app/payments/models.py`. Serves FR-11.

## Problem

A payment has eight states and only nine allowed moves between them. A wrong move loses money: for example, Unknown → Refunded gives money back for a bill that may have been paid. Every action must therefore check the current state first.

## Code before

The first working version (it passed all the tests) repeated the same check in every method:

```python
def complete(self, reason: str) -> None:
    if self.state == PaymentState.SENT_TO_BILLER or self.state == PaymentState.UNKNOWN:
        self._move(PaymentState.COMPLETED, reason)
    else:
        raise InvalidTransition(f"cannot complete in {self.state}")

def refund(self, reason: str) -> None:
    if self.state == PaymentState.FAILED:
        self._move(PaymentState.REFUNDED, reason)
    else:
        raise InvalidTransition(f"cannot refund in {self.state}")
```

There were seven methods like this, plus `is_final`. To answer "what can an Unknown payment do?" you had to read all of them, and forgetting one `else` would silently allow a wrong move.

## AI prompt and answer

Tool: Claude Code (Opus 5.5). The instruction was the task-list entry for this step:

> Commit 2, code: `app/payments/states.py`, one class per state (State pattern), with `Payment.transition_to()` going through the current state. Commit 3, cleanup: refactor, keeping the tests green.

The answer was a base class `State` that refuses every action, and eight small classes that override only the actions they allow.

## Critique

- **Changed from the instruction:** there is no `transition_to(target)`. The caller says what happened (`payment.fail(...)`), and the state decides what comes next. With `transition_to` the caller would still have to know the life cycle.
- **Good:** refusing is the default. A forgotten method means "not allowed", which is the safe mistake for money.
- **Good:** all the rules for one state are in one place. `Unknown` has no `refund()`, so "Unknown is never refunded automatically" is visible in the code.
- **Cost:** `states.py` is about 125 lines, longer than the if/else version. It is worth it only because the life cycle is the most important rule in the module.
- **Limit:** the state classes do not move money. `PaymentService` does that in the same database transaction, so the state and the money cannot disagree.

## Final code

```python
class State:
    """Default behaviour: refuse everything."""

    def complete(self) -> PaymentState:
        return self._refuse("complete")

    def refund(self) -> PaymentState:
        return self._refuse("refund")
    # ... the other five actions


class Unknown(State):
    """We do not know if the biller was paid, so there is no refund() here."""

    name = PaymentState.UNKNOWN

    def complete(self) -> PaymentState:
        return PaymentState.COMPLETED

    def fail(self) -> PaymentState:
        return PaymentState.FAILED


class Payment(Base):
    def complete(self, reason: str) -> None:
        self._move(self._current.complete(), reason)
```

Proof: `tests/payments/test_states.py` tries every action in every state (56 pairs): 9 are allowed and 47 are refused with nothing changed. The same tests passed before and after the refactoring.
