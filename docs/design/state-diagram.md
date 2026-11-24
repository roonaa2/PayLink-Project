# Payment State Diagram

Source: section 2.5 of the project brief. Final states: Completed, Rejected, Refunded.

```mermaid
 stateDiagram-v2
    [*] --> Initiated

    Initiated --> FundsHeld : fraud checks pass and wallet has enough funds
    Initiated --> Rejected : fraud check fails or funds are insufficient

    FundsHeld --> SentToBiller : request sent to biller

    SentToBiller --> Completed : biller confirms
    SentToBiller --> Failed : biller refuses
    SentToBiller --> Unknown : no answer within the 10-second timeout

    Unknown --> Completed : biller later confirms (callback, retry or settlement file)
    Unknown --> Failed : biller later refuses, or reconciliation finds no payment

    Failed --> Refunded : hold released to the wallet

    Completed --> [*]
    Rejected --> [*]
    Refunded --> [*]
```

## Notes
- Unknown is never refunded automatically.
- FR27 states that a customer can request a refund of a completed payment, subject to support approval. However, this conflicts with section 2.5, which defines Completed as a final state.

- Decision: FR-27 is not included in this state diagram. Completed remains final, and no Completed → Refunded transition is added. This conflict should be clarified with the instructor before implementation.