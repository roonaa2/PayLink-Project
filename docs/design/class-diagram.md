# PayLink Domain Class Diagram

```mermaid
classDiagram
    class User {
        <<abstract>>
        +UUID id
        +String name
        +String phone
        +AccountStatus status
        +DateTime blockedUntil
        +block(String reason, DateTime until)
        +unblock()
        +isActive() bool
    }
    class Customer {
        +VerificationLevel level
        +upgradeToVerified()
    }
    class Agent {
        +String shopName
    }
    class Employee {
        +EmployeeRole role
    }
    class Wallet {
        +UUID id
        +availableBalance() Decimal
        +heldBalance() Decimal
        +history() List~LedgerEntry~
        +topUp(Decimal amount, TopUpSource source)
        +hold(Payment payment)
        +capture(Payment payment)
        +release(Payment payment)
        +credit(Decimal amount, EntryType type)
    }
    class LedgerEntry {
        +UUID id
        +EntryType type
        +Decimal availableDelta
        +Decimal heldDelta
        +String description
        +DateTime createdAt
    }
    class Biller {
        +UUID id
        +String name
        +BillCategory category
        +String integrationType
        +bool active
        +addService(BillerService service)
        +disable()
    }
    class BillerService {
        +UUID id
        +String name
        +List~String~ inputFields
        +bool active
        +disable()
    }
    class BillInquiry {
        +String accountRef
        +Decimal amountDue
        +Decimal fee
        +Decimal total
        +DateTime inquiredAt
    }
    class Payment {
        +String reference
        +String idempotencyKey
        +String accountRef
        +Decimal amount
        +Decimal fee
        +Decimal total
        +PaymentState state
        +int retryCount
        +DateTime createdAt
        +transitionTo(PaymentState next, String reason)
        +applyBillerResult(BillerResult result)
        +isFinal() bool
        +canRetry() bool
    }
    class StateChange {
        +PaymentState fromState
        +PaymentState toState
        +String reason
        +DateTime changedAt
    }
    class FeeRule {
        +BillCategory category
        +FeeType type
        +Decimal fixedFee
        +Decimal percentage
        +Decimal minimumFee
        +Decimal tierThreshold
        +Decimal lowTierFee
        +Decimal highTierFee
        +calculate(Decimal amount) Decimal
    }
    class Promotion {
        +Date startDate
        +Date endDate
        +isActiveOn(Date day) bool
    }
    class LimitPolicy {
        +VerificationLevel level
        +Decimal minSinglePayment
        +Decimal maxSinglePayment
        +Decimal dailyLimit
        +check(Decimal amount, Decimal paidToday) LimitCheckResult
    }
    class Notification {
        +Channel channel
        +String message
        +NotificationStatus status
        +int attempts
        +markSent()
        +recordFailure()
    }
    class AuditRecord {
        +UUID id
        +String action
        +String targetRef
        +String reason
        +String oldValue
        +String newValue
        +DateTime createdAt
    }
    class PaymentState {
        <<enumeration>>
        Initiated
        Rejected
        FundsHeld
        SentToBiller
        Completed
        Failed
        Unknown
        Refunded
    }
    class VerificationLevel {
        <<enumeration>>
        Basic
        Verified
    }
    class EntryType {
        <<enumeration>>
        TopUp
        Hold
        Capture
        Release
        Fee
        Commission
        Refund
    }
    class BillCategory {
        <<enumeration>>
        Electricity
        Water
        MobileTopUp
        Internet
    }

    User <|-- Customer
    User <|-- Agent
    User <|-- Employee
    User "0..1" --> "0..1" Wallet : owns
    Wallet "1" *-- "*" LedgerEntry : records
    LedgerEntry "*" --> "0..1" Payment : caused by
    Customer "1" --> "*" Payment : pays
    Agent "0..1" --> "*" Payment : pays on behalf of customer
    Payment "*" --> "1" BillerService : for
    Payment "1" *-- "*" StateChange : history
    Payment "1" --> "*" Notification : triggers
    Biller "1" *-- "1..*" BillerService : offers
    Customer "1" --> "*" BillInquiry : runs
    BillInquiry "*" --> "1" BillerService : about
    Promotion "*" --> "1" Biller : zero fee for
    AuditRecord "*" --> "1" User : actor
    Payment ..> FeeRule : fee calculated by
    BillInquiry ..> FeeRule : fee calculated by
    Payment ..> LimitPolicy : checked against
    Payment --> PaymentState : state
    StateChange --> PaymentState : from and to
    Customer --> VerificationLevel : level
    LimitPolicy --> VerificationLevel : applies to
    LedgerEntry --> EntryType : type
    Biller --> BillCategory : category
    FeeRule --> BillCategory : applies to
```
