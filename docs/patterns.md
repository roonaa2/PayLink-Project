# Pattern notes: Fees (Strategy) and Notifications (Observer)

Note on history: both patterns were in the first version of the code (written with Claude). The "without the pattern" snippets show the alternative for comparison. They were never committed.

## Strategy: fee calculation

**Problem:** electricity and water have a fixed fee, mobile a percentage with a minimum, internet two tiers.

**Without the pattern (illustration)**
```python
if category in ("electricity", "water"):
    fee = Decimal("2.50")
elif category == "mobile":
    fee = max(amount * Decimal("0.015"), Decimal("1.00"))
elif category == "internet":
    fee = Decimal("2.00") if amount <= 200 else Decimal("4.00")
```

**Final code** (`app/fees/service.py`): one function per fee type, chosen from `STRATEGIES` by the `type` in the config.

**Gain:** a new fee type is a new function and one entry; values change in the config only.
**Critique:** for three short rules it is more code than `if/else`. A wrong `type` in the config fails only at run time with `KeyError`.

## Observer: notifications

**Problem:** one payment event must reach SMS and push, and maybe email later.

**Without the pattern (illustration)**
```python
def on_payment(event):
    send_sms(event)
    send_push(event)
```

**Final code** (`app/notifications/service.py`): `PaymentEvents` is the subject; each `ChannelObserver` subscribes and handles its own retries.

**Gain:** a new channel is one `subscribe` call; one failing channel does not stop the others.
**Critique:** observers run one after another, retries have no delay, and only `ConnectionError` is retried.

