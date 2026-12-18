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

## My critique (Asmaa Farouq)

**What I did not accept.** My own instruction asked for `transition_to(target)`. When I looked at the answer, I saw that this would leave the caller choosing the next state, which means the caller still has to know the whole life cycle. I kept the AI's other idea instead: the caller says what happened (`payment.fail(...)`) and the current state decides where to go. Then the rules live in one file only.

**What I like.**
- The base `State` refuses everything. If someone forgets a method, the result is "not allowed", not a wrong move. For money, that is the safer mistake.
- Each state shows its own rules. `Unknown` has no `refund()`, so you can see the rule "Unknown is never refunded automatically" in the code instead of searching for it.
- It paid off later. When I added reconciliation, settling an Unknown payment uses the same `complete()` and `fail()`. I wrote no new state checks, and a wrong move is still impossible.

**What it costs.** `states.py` is longer than the if/else version, and a new teammate has to open two files (`models.py` and `states.py`) to follow one payment. I accept this only because the life cycle is the most important rule in my module. For a small object with two or three states, I would keep a simple if.

**What the pattern does not do.** A state object only says whether a move is allowed. It does not move money or talk to the biller. `PaymentService` changes the state and the wallet in the same database transaction. That is what stops the state and the money from disagreeing, not the pattern.

**How I checked it.** The 56 state/action tests were written before the refactoring, and they passed the same way before and after it.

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
