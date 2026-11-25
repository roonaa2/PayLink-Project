# PayLink Requirements

## 1. Problem summary

PayLink lets people in Egypt pay their electricity, water, mobile and internet bills from a **digital wallet**, either in the mobile app or at an **agent** (a small shop with a PayLink terminal). We are building the **backend**: it holds the wallets, talks to the bill companies (**billers**) and moves the money.

PayLink earns a small **service fee** on each payment and gives agents 40% of it as **commission**.

Because PayLink holds real customers' money, the system must:

- **be correct with money:** never charge twice, never let a balance go negative, and record every movement in a ledger
- **handle failures safely:** hold the money before calling the biller, refund it if the biller refuses, and keep it held if the biller does not answer
- **be easy to extend:** adding a biller changes only its connector
- **handle the busiest day:** 100 payments per second, and one biller going down does not stop the others

```mermaid
flowchart LR
    C["Customer"] --> P(("PayLink<br/>backend"))
    A["Agent"] --> P
    AD["Admin"] --> P
    S["Support"] --> P
    P <--> B["Billers<br/>ElectroCo, AquaCo,<br/>TopUpNet, NetCo"]
    P --> M["SMS and push<br/>provider"]
```

*Figure 1: Who uses PayLink and which systems it connects to.*

## 2. Stakeholders

| Stakeholder | What they need |
|---|---|
| **Customer** | Pay bills easily, see the fee first, never be charged twice |
| **Agent** | Pay for walk-in customers and receive commission |
| **Admin** | Manage billers, fees and limits without redeploying |
| **Support employee** | Find any payment, see its history, block accounts |
| **Billers** | Receive correct payments, each with a unique reference |
| **SMS and push provider** | Deliver receipts and failure messages |
| **PayLink management** | Correct fee income and commission records |
| **Regulator** | A full audit trail of every money movement |

## 3. User stories

Each story US-n covers requirement FR-n of the brief. Priorities follow the brief (Must, Should, Could).

### US-1: Customer Registration and Basic Verification

| Field | Details |
|---|---|
| **Requirement** | FR-1 · **Must** |
| **Description** | **As** a customer<br>**I like** to register an account and complete basic verification<br>**So** I can access the platform and use its basic features |
| **Acceptance criteria** | **Given** I am a new customer on the registration page with valid required details<br>**When** I submit the registration form and complete the basic verification step<br>**Then** my account is created and assigned a basic verification level, and I am logged in |

### US-2: Customer Verification Upgrade and Higher Limits

| Field | Details |
|---|---|
| **Requirement** | FR-2 · **Should** |
| **Description** | **As** a registered customer with basic verification<br>**I like** to upgrade my account to verified status<br>**So** I can unlock higher usage limits on the platform |
| **Acceptance criteria** | **Given** I am logged in as a customer with basic verification level<br>**When** I submit the required verification information and get approved<br>**Then** my account status is updated to verified and my account limits are automatically raised |

### US-3: View Wallet Balance and Transaction History

| Field | Details |
|---|---|
| **Requirement** | FR-3 · **Must** |
| **Description** | **As** a customer<br>**I like** to view my wallet balance, including available and held funds, and my transaction history<br>**So** I can track my available money, held amounts and past activities |
| **Acceptance criteria** | **Given** I am a logged-in customer with an active wallet<br>**When** I open my wallet history view<br>**Then** I see my current available balance, held balance, and a list of past transactions with their details |

### US-4: Wallet Top-Up via Simulated Card or Agent Cash

| Field | Details |
|---|---|
| **Requirement** | FR-4 · **Must** |
| **Description** | **As** a customer<br>**I like** to top up my wallet using a simulated card or agent cash<br>**So** I can add funds to my available balance for transactions |
| **Acceptance criteria** | **Given** I am a logged-in customer within my current account limits<br>**When** I start a top-up with a valid amount using a simulated card or agent cash and the top-up succeeds<br>**Then** my wallet's available balance increases by the top-up amount and the transaction is recorded in my history |

### US-5: Ledger-Backed Balance Changes and Computation

| Field | Details |
|---|---|
| **Requirement** | FR-5 · **Must** |
| **Description** | **As** a platform user<br>**I like** every balance change to be recorded as a ledger entry and balances to be computed from the ledger<br>**So** all wallet balances are auditable, accurate and consistent |
| **Acceptance criteria** | **Given** a wallet with an existing ledger history<br>**When** any balance change occurs (such as a top-up, hold or deduction)<br>**Then** a matching ledger entry is created and the resulting balance is the sum of the ledger entries |

### US-6: Manage Billers and Services

| Field | Details |
|---|---|
| **Requirement** | FR-6 · **Must** |
| **Description** | **As** an admin<br>**I like** to add, edit and disable billers and services<br>**So** I can keep the billing options up to date and control which services are active on the platform |
| **Acceptance criteria** | **Given** I am logged in as an admin<br>**When** I add a new biller, update an existing one, or disable an active biller with valid data<br>**Then** the system saves the changes, and disabled billers are no longer available for new customer selection or payments |

### US-7: View Billers and Required Input Fields

| Field | Details |
|---|---|
| **Requirement** | FR-7 · **Must** |
| **Description** | **As** a customer<br>**I like** to see the billers and what each one needs<br>**So** I enter the right details |
| **Acceptance criteria** | **Given** active billers exist in the system<br>**When** a user requests the biller list<br>**Then** only enabled billers are displayed<br><br>**Given** ElectroCo and TopUpNet services are selected<br>**When** the customer views their forms<br>**Then** the meter number and mobile number inputs are shown<br><br>**Given** an inactive billing service<br>**When** the available options are shown<br>**Then** it is left out |

### US-8: See the Full Price Before Paying (Bill Inquiry)

| Field | Details |
|---|---|
| **Requirement** | FR-8 · **Must** |
| **Description** | **As** a customer<br>**I like** to see the amount, fee and total before I pay<br>**So** I know exactly what will leave my wallet |
| **Acceptance criteria** | **Given** ElectroCo reports 350.00 EGP due<br>**When** the customer runs an inquiry<br>**Then** the system shows amount 350.00, fee 2.50 and total 352.50<br><br>**Given** a promotion on AquaCo<br>**When** the customer inquires about AquaCo<br>**Then** the fee shown is 0.00<br><br>**Given** the meter number does not exist<br>**When** the customer inquires<br>**Then** the system shows "bill not found" and creates no payment<br><br>**Given** the biller is down or past the timeout<br>**When** the customer inquires<br>**Then** the system shows "biller unavailable" and other billers still work |

### US-9: Pay a Bill from the Wallet

| Field | Details |
|---|---|
| **Requirement** | FR-9 · **Must** |
| **Description** | **As** a customer<br>**I like** to pay a bill from my wallet<br>**So** I don't have to queue at the biller's office |
| **Acceptance criteria** | **Given** 1,000 EGP available and a total of 352.50<br>**When** the customer confirms<br>**Then** the payment is Completed and the available balance is 647.50<br><br>**Given** a completed payment<br>**When** the ledger is checked<br>**Then** it has the charge and PayLink's fee income<br><br>**Given** only 100 EGP available<br>**When** the customer pays 352.50<br>**Then** the payment is Rejected ("insufficient funds"), the balance is unchanged and the biller is not called |

### US-10: Repeated Request Returns the Original Result

| Field | Details |
|---|---|
| **Requirement** | FR-10 · **Must** |
| **Description** | **As** a customer<br>**I like** a repeated request to return the original result<br>**So** a slow network never charges me twice |
| **Acceptance criteria** | **Given** a completed payment with key K1<br>**When** the same request with K1 is sent again<br>**Then** no new payment is created and the original result is returned<br><br>**Given** the payment with K1 is in SentToBiller<br>**When** the same request arrives<br>**Then** the current state is returned and no second payment starts<br><br>**Given** K1 was used with 350 EGP<br>**When** it is sent again with a different amount<br>**Then** the system rejects it as a conflict (suggested decision, to be confirmed by the team) |

### US-11: Follow the Payment Life Cycle Only

| Field | Details |
|---|---|
| **Requirement** | FR-11 · **Must** |
| **Description** | **As** a support employee<br>**I like** every payment to follow the defined life cycle<br>**So** its history is trustworthy |
| **Acceptance criteria** | **Given** a payment in FundsHeld<br>**When** the request is sent to the biller<br>**Then** it moves to SentToBiller<br><br>**Given** a payment in Initiated<br>**When** something tries to move it to Completed<br>**Then** the system refuses and the state is unchanged<br><br>**Given** a Completed payment<br>**When** a late "failed" message arrives<br>**Then** the state stays Completed and the event is logged |

### US-12: Hold Funds Before Calling the Biller

| Field | Details |
|---|---|
| **Requirement** | FR-12 · **Must** |
| **Description** | **As** a customer<br>**I like** my money reserved before the biller is called<br>**So** the payment cannot fail because the money was spent elsewhere |
| **Acceptance criteria** | **Given** 1,000 EGP and a 352.50 payment<br>**When** it reaches FundsHeld<br>**Then** available is 647.50, held is 352.50 and the biller has not been called<br><br>**Given** AquaCo refuses with an error code<br>**When** the payment becomes Failed<br>**Then** the hold is released and the payment becomes Refunded<br><br>**Given** the refund happened<br>**When** the customer is notified<br>**Then** an SMS with a clear reason is sent |

### US-13: Mark Slow Payments as Unknown

| Field | Details |
|---|---|
| **Requirement** | FR-13 · **Must** |
| **Description** | **As** a customer<br>**I like** to be told my payment is "being processed" when the biller is slow<br>**So** I don't pay again or lose money |
| **Acceptance criteria** | **Given** ElectroCo takes 12 seconds<br>**When** the 10-second timeout passes<br>**Then** the payment becomes Unknown, the money stays held and the customer sees "processing"<br><br>**Given** a payment is Unknown<br>**When** the system decides what to do<br>**Then** it is not refunded automatically |

### US-13.2: Re-query Unknown Payments

| Field | Details |
|---|---|
| **Requirement** | FR-13 · **Must** |
| **Description** | **As** the business<br>**I like** unclear payments to be re-checked automatically<br>**So** we find the real outcome without manual work |
| **Acceptance criteria** | **Given** an Unknown payment<br>**When** 1, 5 and 15 minutes pass<br>**Then** the biller is re-queried after each<br><br>**Given** a re-query shows the biller received it<br>**When** processed<br>**Then** the payment becomes Completed<br><br>**Given** a re-query shows the biller refused<br>**When** processed<br>**Then** it becomes Failed, then Refunded<br><br>**Given** all 3 re-queries are unclear<br>**When** the last ends<br>**Then** it stays Unknown and waits for reconciliation |

### US-14: Accept TopUpNet Callbacks and Ignore Duplicates

| Field | Details |
|---|---|
| **Requirement** | FR-14 · **Must** |
| **Description** | **As** the business<br>**I like** to accept asynchronous callbacks and ignore repeats<br>**So** a customer is never charged or credited twice |
| **Acceptance criteria** | **Given** TopUpNet responds with "accepted" and the payment stays in SentToBiller<br>**When** an asynchronous callback confirms success<br>**Then** the payment status changes to Completed<br><br>**Given** the same starting situation<br>**When** the callback reports a failure<br>**Then** the payment is marked Failed and the held money is released<br><br>**Given** a payment has reached Completed<br>**When** a duplicate success callback is received<br>**Then** no extra balance change is applied and the repeated event is logged |

### US-15: Support Multiple Billers

| Field | Details |
|---|---|
| **Requirement** | FR-15 · **Must** |
| **Description** | **As** a customer<br>**I like** to pay electricity, water, mobile top-up and (optionally) internet bills in the same app<br>**So** I don't need a different channel for each company |
| **Acceptance criteria** | **Given** ElectroCo, AquaCo, TopUpNet and NetCo are active with different formats<br>**When** I choose a biller and submit a payment request<br>**Then** each payment is processed and I receive a result for each |

### US-16: Calculate Service Fees

| Field | Details |
|---|---|
| **Requirement** | FR-16 · **Must** |
| **Description** | **As** a customer<br>**I like** the service fee to be calculated according to the bill type and any active promotion<br>**So** I know the exact total I need to pay before completing a transaction |
| **Acceptance criteria** | **Given** a customer is making a payment for a bill<br>**When** the system calculates the service fee<br>**Then** it follows the correct fee rule for the bill type, and applies a zero fee if an active promotion exists for that biller |

### US-17: Agent Makes a Payment

| Field | Details |
|---|---|
| **Requirement** | FR-17 · **Should** |
| **Description** | **As** an agent<br>**I like** to make bill payments on behalf of customers<br>**So** customers can pay their bills through PayLink agents and I can earn a commission |
| **Acceptance criteria** | **Given** an agent is logged in and a customer has sufficient wallet funds<br>**When** the agent successfully completes a payment on behalf of the customer<br>**Then** the system processes the payment and credits the agent's wallet with 40% of the service fee as commission |

### US-18: Enforce Payment Limits

| Field | Details |
|---|---|
| **Requirement** | FR-18 · **Must** |
| **Description** | **As** a customer<br>**I like** to be told when a payment exceeds the single-payment or daily limit<br>**So** I understand why my payment cannot be processed |
| **Acceptance criteria** | **Given** a customer tries to make a payment that exceeds the single-payment limit of 10,000 EGP or their daily limit (5,000 EGP for basic accounts, 30,000 EGP for verified accounts)<br>**When** the system validates the payment<br>**Then** it rejects the payment and shows a clear reason saying which limit was exceeded |

### US-19: Detect Suspicious Payment Activity

| Field | Details |
|---|---|
| **Requirement** | FR-19 · **Should** |
| **Description** | **As** an admin<br>**I like** accounts to be blocked automatically when they make more than 5 payments within 60 seconds<br>**So** suspicious or fraudulent payment activity is prevented |
| **Acceptance criteria** | **Given** an account has made 5 payments within the last 60 seconds<br>**When** the account tries to make another payment within that period<br>**Then** the system blocks the account for 10 minutes and prevents further payments during that time |

### US-20: Search Payment History

| Field | Details |
|---|---|
| **Requirement** | FR-20 · **Must** |
| **Description** | **As** a support employee<br>**I like** to search for a payment by its unique reference number and view its full history<br>**So** I can investigate payment issues and help customers |
| **Acceptance criteria** | **Given** a support employee is logged in and has a valid payment reference number<br>**When** the employee searches for that payment<br>**Then** the system shows the payment details and its full history, including its status and recorded transactions |

### US-21: Block and Unblock Customer Accounts

| Field | Details |
|---|---|
| **Requirement** | FR-21 · **Should** |
| **Description** | **As** a support employee<br>**I like** to block and unblock customer accounts<br>**So** I can prevent suspicious or unauthorized activity and restore access when appropriate |
| **Acceptance criteria** | **Given** a support employee is logged in and selects a customer account<br>**When** the employee chooses to block or unblock the account<br>**Then** the system updates the account status and prevents payments from blocked accounts |

### US-22: Notify Customer on Payment Completion or Failure

| Field | Details |
|---|---|
| **Requirement** | FR-22 · **Must** |
| **Description** | **As** a customer<br>**I like** to receive an SMS and a push notification when my payment completes or fails<br>**So** I know the outcome without checking the app |
| **Acceptance criteria** | **Given** a payment moves to Completed<br>**When** the transition happens<br>**Then** an SMS and a push notification are sent with the biller name, amount and payment reference<br><br>**Given** a payment moves to Failed and is refunded<br>**When** the customer is notified<br>**Then** the SMS states a clear reason (for example, the biller's error) |

### US-23: Retry Failed Notifications

| Field | Details |
|---|---|
| **Requirement** | FR-23 · **Should** |
| **Description** | **As** the business<br>**I like** failed SMS or email messages to be retried automatically<br>**So** temporary provider problems do not cause missed notifications |
| **Acceptance criteria** | *Scenario 1: notification fails on first attempt*<br>**Given** an SMS fails to send<br>**When** the system handles the failure<br>**Then** it retries up to 3 times<br><br>*Scenario 2: notification succeeds after retry*<br>**Given** a retry succeeds<br>**When** it is processed<br>**Then** the notification is marked "delivered" and no more retries are made<br><br>*Scenario 3: all retry attempts fail*<br>**Given** all 3 retries fail<br>**When** the last retry ends<br>**Then** the notification is marked "undelivered" and logged |

### US-24: Edit Fees and Limits Without Redeploying

| Field | Details |
|---|---|
| **Requirement** | FR-24 · **Should** |
| **Description** | **As** an admin<br>**I like** to edit fee values and payment limits from configuration<br>**So** business rule changes take effect without redeploying the system |
| **Acceptance criteria** | *Scenario 1*<br>**Given** I am logged in as an admin<br>**When** I change the electricity fee from 2.50 to 3.00 EGP<br>**Then** the next bill inquiry shows a fee of 3.00 without a restart<br><br>*Scenario 2*<br>**Given** I enter an invalid value (negative or non-numeric)<br>**When** I save<br>**Then** the system rejects it and keeps the old value<br><br>*Scenario 3*<br>**Given** a payment is already in progress<br>**When** the fee is changed<br>**Then** that payment keeps the fee it was quoted |

### US-25: Audit Log for Money Movements and Admin Actions

| Field | Details |
|---|---|
| **Requirement** | FR-25 · **Must** |
| **Description** | **As** an auditor or admin<br>**I like** every money movement and admin action recorded in an audit log<br>**So** I can always find out who did what, when and why |
| **Acceptance criteria** | **Given** any money movement<br>**When** it happens<br>**Then** an audit record is saved with who, when, why, amount and payment reference<br><br>**Given** an admin is logged into the system<br>**When** the admin performs an action, such as updating a fee or limit<br>**Then** the system records the admin's identity, the action, the old value, the new value and the timestamp in the audit log |

### US-26: Daily Reconciliation Report

| Field | Details |
|---|---|
| **Requirement** | FR-26 · **Should** |
| **Description** | **As** a support employee<br>**I like** the system to compare PayLink's payments with the biller's settlement file every night<br>**So** any difference is found and reviewed |
| **Acceptance criteria** | **Given** a settlement file and PayLink records that match<br>**When** reconciliation runs<br>**Then** those payments are marked "matched"<br><br>**Given** a payment exists in both PayLink records and the settlement file, but the details do not match (for example, amount or status)<br>**When** reconciliation runs<br>**Then** the system marks the payment as mismatched and flags the difference in the reconciliation report for support review<br><br>**Given** an Unknown payment is in the file as paid<br>**When** reconciliation runs<br>**Then** it becomes Completed<br><br>**Given** an Unknown payment is not in the file<br>**When** reconciliation runs<br>**Then** it becomes Failed (then Refunded) |

### US-27: Request Refund of a Completed Payment

| Field | Details |
|---|---|
| **Requirement** | FR-27 · **Could** |
| **Description** | **As** a customer<br>**I like** to request a refund for a completed payment<br>**So** I can get my money back if the payment was a mistake |
| **Acceptance criteria** | *Scenario 1: refund request*<br>**Given** a Completed payment<br>**When** the customer submits a refund request with a reason<br>**Then** the request becomes Pending Approval with no money movement<br><br>*Scenario 2: refund approved*<br>**Given** a pending refund request<br>**When** support approves it<br>**Then** the amount is credited to the customer's wallet, recorded in the ledger, and the customer is notified<br><br>*Scenario 3: refund rejected*<br>**Given** a pending refund request<br>**When** support rejects it<br>**Then** no money moves, and the customer is notified with the rejection reason |

### US-28: View Daily Totals

| Field | Details |
|---|---|
| **Requirement** | FR-28 · **Could** |
| **Description** | **As** an admin<br>**I like** to see daily totals of payments, fees, commissions and failures per biller<br>**So** I can monitor the business |
| **Acceptance criteria** | **Given** daily payment, fee, commission and biller records are available<br>**When** the system generates the daily summary<br>**Then** it shows total payments, fees earned, commissions paid, and failed payment counts per biller |

## 4. Non-functional requirements

| ID | Category | Priority | Requirement | Measurable target |
|---|---|---|---|---|
| **NFR-1** | Correctness / Data integrity | Must | The system must never charge a customer twice for the same payment, and a wallet balance must never become negative. | 0 double charges and 0 negative balances across all duplicate-request and concurrency tests |
| **NFR-2** | Resilience / Availability | Must | A failure or slowdown of one biller must not stop payments to other billers, and must not leave customers' money in an unclear state. | While one biller is down or slow, payments to all other billers continue with a success rate of at least 99% and the same response time as normal. Payments to the failed biller return a response within 10 seconds (the biller timeout). |
| **NFR-3** | Performance / Scalability | Must | The system must handle the busiest days of the month, when many customers pay at the same time, without slowing down or losing payments. | At least 100 payments per second sustained for 1 minute against the mock billers, shown in a load-test report |
| **NFR-4** | Auditability / Traceability | Must | Every money movement and every admin action must be recorded, so the company can always prove who did what, when and why. | 100% of money movements (top-ups, holds, charges, releases, refunds and commissions) and admin actions have an audit record with who, when and why, checked by an automated test |
| **NFR-5** | Reliability / Notification Delivery | Should | The system must handle notification delivery failures without affecting the completion of a payment. | Failed SMS or email notifications are retried up to 3 times. If delivery still fails, the notification is marked as undelivered, while the payment remains completed. |
| **NFR-6** | Reliability / Biller Timeout Handling | Must | The system must handle biller timeouts without leaving the payment in an unclear state or incorrectly releasing the customer's money. | If a live biller does not respond within 10 seconds, the payment transitions to **Unknown**, and the held funds remain reserved until the payment result is confirmed. |

## 5. Priority summary

| Priority | Count | User stories |
|---|---|---|
| **Must** | 19 requirements (20 stories) | US-1, US-3 to US-16 (including US-13.2), US-18, US-20, US-22, US-25 |
| **Should** | 7 | US-2, US-17, US-19, US-21, US-23, US-24, US-26 |
| **Could** | 2 | US-27, US-28 |

## 6. Ambiguities and decisions

| ID | Ambiguity | Decision / Status |
|---|---|---|
| A-1 | Which database will be used for the system? | PostgreSQL was selected as the database. |
| A-2 | Will account verification be performed using real identity documents or simulated verification? | To be decided by the team. |
| A-3 | Will wallet top-ups use a real payment gateway or a simulated card/agent cash process? | Top-ups will be simulated for the project. |
| A-4 | How will the system handle a biller that does not respond within 10 seconds? | The payment will move to **Unknown**, and the held funds will remain reserved until the result is confirmed. |
| A-5 | How will duplicate payment requests be handled? | The system will use an idempotency key to prevent duplicate charges. |
| A-6 | Which notification channels will be implemented? | SMS and push notifications are required; the implementation approach is to be decided by the team. |
| A-7 | How will biller integrations be implemented without connecting to real external companies? | Mock biller services will be used during development and testing. |
| A-8 | How will refunds for completed payments be handled? | Customers can request a refund, and Support must approve it. The detailed refund workflow is to be decided by the team. |
