# Architecture Decision Records

## ADR-1: Use a modular monolith

**Decision**

Use a modular monolith, with clear module boundaries and in-process calls.

**Options compared**

- Modular monolith
- Microservices
- Plain layered application

**Why**

A payment is an atomic operation that moves money in one database transaction. Splitting Payments and Wallet into separate services would require distributed transactions and add deployment, scaling, and failure-handling complexity. A modular monolith keeps payments consistent while keeping the modules independent enough to split later.

## ADR-2: Use direct calls for money operations and RabbitMQ for notifications

**Decision**

Modules communicate with direct method calls for synchronous business operations. Notifications are sent asynchronously through RabbitMQ events.

**Options compared**

- Direct calls for everything
- Events for everything
- Direct calls for money operations and events for notifications

**Why**

Money operations must remain synchronous and ordered. Notifications must not block or delay payment processing, so they are published through RabbitMQ and handled by a worker.

## ADR-3: Keep module data ownership

**Decision**

Each module owns its database tables and exposes interfaces to other modules. Other modules must not query or modify another module's tables directly.

**Options compared**

- Separate data ownership through module interfaces
- One shared database schema accessible by every module

**Why**

Module-owned data reduces coupling, protects business invariants, and keeps modules replaceable. It also makes a future service split easier by allowing a module to use a separate database.

## ADR-4: Configure wallet rules and audit all changes

**Decision**

Business limits and blocks are data-driven and configurable:

- Single-payment and daily limits come from `limit_policies`.
- The velocity rule comes from settings: more than 5 payments in 60 seconds blocks the account for 10 minutes.

Every wallet and account change must be traceable. Ledger entries, blocks, unblocks, upgrades, and refunds create an `AuditRecord` containing the actor, timestamp, reason, old value, and new value.

**Why**

Configuration allows administrators to change limits without changing code. Auditing makes money movements and account changes reviewable and supports security and reconciliation.

## ADR-5: Expose a public Accounts and Wallet interface

**Decision**

Other modules use these public methods:

- `hold`
- `capture`
- `release`
- `credit`
- `get_balances`
- `check_limits`
- `is_blocked`
- `refund`

The module uses these exceptions for invalid or rejected operations:

- `InsufficientFunds`
- `LimitExceeded`
- `AccountBlocked`
- `InvalidOperation`

**Why**

A small public interface hides ledger and balance details while keeping a consistent contract for Payments and other modules.

## ADR-6: Add a COMPANY user for PayLink income

**Decision**

Create a `COMPANY` user type with one seeded wallet for PayLink's fee income.

**Why**

Every ledger entry requires a wallet. The company wallet provides a valid destination for fees and income. The same company user is used as the actor for system-generated audit records.
