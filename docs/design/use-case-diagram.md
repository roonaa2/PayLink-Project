```mermaid
flowchart LR
    Customer["Customer"]
    Agent["Agent"]
    Admin["Admin"]
    Support["Support Employee"]
    Biller["External Biller Systems"]
    Notification["SMS / Push Notification Provider"]

    subgraph PayLinkSystem["PayLink System"]
        UC1(["Register Account"])
        UC2(["Upgrade Verification Level"])

        UC3(["View Wallet Balance"])
        UC4(["View Transaction History"])
        UC5(["Top Up Wallet"])

        UC6(["View Billers and Services"])
        UC7(["Perform Bill Inquiry"])
        UC8(["Pay Bill"])

        UC9(["Calculate Service Fee"])
        UC10(["Check Idempotency Key"])
        UC11(["Perform Fraud Checks"])
        UC12(["Hold Wallet Funds"])
        UC13(["Submit Payment to Biller"])

        UC14(["Handle Biller Callback"])
        UC15(["Send SMS and Push Notifications"])
        UC16(["Pay on Behalf of Customer"])
        UC17(["Record Agent Commission"])

        UC18(["Manage Billers and Services"])
        UC19(["Manage Fees and Limits"])
        UC20(["View Daily Totals"])

        UC21(["Search Payment by Reference"])
        UC22(["View Full Payment History"])
        UC23(["Block / Unblock Account"])

        UC24(["Request Refund"])
        UC25(["Approve Refund Request"])
        UC26(["Process Approved Refund"])
        UC27(["Release Held Funds After Failure"])

        UC28(["Receive Settlement File"])
        UC29(["Generate Reconciliation Report"])
        UC30(["Review Reconciliation Differences"])
    end

    Customer --- UC1
    Customer --- UC2
    Customer --- UC3
    Customer --- UC4
    Customer --- UC5
    Customer --- UC6
    Customer --- UC7
    Customer --- UC8
    Customer --- UC24

    Agent --- UC5
    Agent --- UC16

    Admin --- UC18
    Admin --- UC19
    Admin --- UC20

    Support --- UC21
    Support --- UC22
    Support --- UC23
    Support --- UC25
    Support --- UC30

    Biller --- UC7
    Biller --- UC13
    Biller --- UC14
    Biller --- UC28

    Notification --- UC15

    UC8 -.->|"<<include>>"| UC9
    UC8 -.->|"<<include>>"| UC10
    UC8 -.->|"<<include>>"| UC11
    UC8 -.->|"<<include>>"| UC12
    UC8 -.->|"<<include>>"| UC13

    UC16 -.->|"<<include>>"| UC8

    UC17 -.->|"<<extend>>" [Payment completed by agent]| UC8

    UC15 -.->|"<<extend>>" [Payment completed or failed]| UC8

    UC27 -.->|"<<extend>>" [Biller confirms payment failure]| UC8

    UC25 -.->|"<<include>>"| UC26

    UC29 -.->|"<<include>>"| UC28
```
