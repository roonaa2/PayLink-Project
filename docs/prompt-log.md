# Prompt Log

| # | Date | Author | Stage | Tool and model | Prompt | Summary of answer | Verdict and why |
|---|---|---|---|---|---|---|---|
| 1 | 2026-11-24 | Your name | Design (sequence diagram) | Claude (model name) | **Context:** PayLink, use case Pay a Bill. Participants: Customer, Payment, Biller, Wallet.<br>**Task:** Write a Mermaid sequenceDiagram.<br>**Input:**<br>1. Customer calls its own method payBill (a message from Customer to Customer), then Payment.submitPayment().<br>2. Payment asks Biller.processPayment(payment).<br>3. If the Biller rejects the payment, Payment returns FAILED to Customer.<br>4. If the Biller accepts the payment, Payment asks Wallet.deductAmount().<br>5. If the amount is deducted successfully: COMPLETED, else FAILED.<br>**Constraints:**<br>- Use alt / else.<br>- Use dashed arrows for answers.<br>- Use exactly these method names.<br>- Do not add extra participants or methods.<br>**Output:** ONLY the Mermaid code, in one code block. | Correct Mermaid diagram, but it deducted money directly with no hold, no Ledger, no UNKNOWN path and no notifications. | **Fixed.** I asked to include the missing payment details, such as service fees, total amount calculation, fraud checks, and holding wallet funds before contacting the biller. |
| 2 | 2026-11-23 | Asmaa Farouq | Requirements | Claude | "Write user stories for requirements FR-8 to FR-14 of the attached PayLink brief, with given/when/then acceptance criteria." | 12 user stories for FR-8 to FR-14, linked to hard cases #1, #2, #3 and #6, plus a list of ambiguities | **Accepted.** Every criterion was testable and the stories covered failure cases (timeout, refusal, duplicates), not only the happy path. |
| 3 | 2026-11-23 | Asmaa Farouq | Requirements | Claude | "Rewrite these user stories in our team template (screenshot attached): story ID, story name, description (As / I like / So) and acceptance criteria (Given / When / Then)." | The same stories laid out in the template fields | **Accepted.** Matched the team template. |
| 4 | 2026-11-23 | Asmaa Farouq | Requirements | Claude | "List the names of all 28 user stories, one per requirement FR-1 to FR-28, with their priority." | 28 story names with MoSCoW priorities: 19 Must, 7 Should, 2 Could | **Accepted.** Priorities checked against the requirements table in the brief. |
| 5 | 2026-11-23 | Asmaa Farouq | Requirements | Claude | "Write all the user stories, keeping every acceptance criterion for one requirement under the same story ID." | All stories with numbered criteria (AC1, AC2…); US13 and US15 split into two stories | **Fixed.** The AI added "AC1/AC2" labels that are not in our template. Follow-up prompt: "Remove the AC labels so each criterion starts with Given." The output then matched the template. |
| 6 | 2026-11-23 | Asmaa Farouq | Requirements | Claude | "Fix the formatting of stories 12 to 14 in our Google Doc so they match the other stories. Do not change anything else." | Stories 12–14 reformatted: one line per As / I like / So and Given / When / Then, only keywords bold, AC labels removed, ID corrected to US-13.2 | **Fixed.** These stories had been pasted with all text bold and old AC labels. We checked the doc afterwards and nothing outside stories 12–14 changed. |
| 7 | 2026-11-24 | Asmaa Farouq | Design | Claude | The structured prompt in Appendix A | 16 domain classes and 4 enumerations with responsibilities and FRs covered, relationships with multiplicities, Mermaid code, assumptions and open questions | **Fixed.** FeeRule, LimitPolicy and the four enumerations had no relationship lines, so they looked like forgotten classes. Fixed in entry 8. |
| 8 | 2026-11-24 | Asmaa Farouq | Design | Claude | "Add relationship lines to this Mermaid class diagram so that FeeRule, LimitPolicy and the four enumerations are no longer unconnected. Use dashed arrows (..>) where a class only uses another, and do not change anything else. Return the full updated code." | Full diagram with 10 new lines: dependencies from Payment and BillInquiry to FeeRule and from Payment to LimitPolicy, and associations to the enumerations | **Accepted.** Every element is connected and the code renders. The AI also added BillInquiry → FeeRule; we kept it because the inquiry shows the fee (FR-8). |

## Entries where the AI was wrong and we fixed it

- **Entry 1:** the pay-a-bill sequence diagram charged the wallet directly, with no hold, ledger, Unknown path or notifications.
- **Entry 5:** acceptance-criteria labels that did not match our template.
- **Entry 7:** six unconnected elements in the class diagram.

## Appendix A: the class diagram prompt (entry 7)

```
Role:
You are a senior software engineer who designs domain models for payment systems.

Context:
PayLink is a bill-payment backend. Customers pay electricity, water, mobile
top-up and internet bills from a wallet. Agents pay on behalf of customers and
earn commission. Admins manage billers, fees and limits. Support employees
search payments and block accounts. The functional requirements FR-1 to FR-28
are in the attached brief (sections 2 and 3).

Task:
Propose the minimum set of domain classes that covers every "Must"
requirement, then draw them as a class diagram.

Constraints:
- Use object-oriented design.
- Domain classes only: no database, UI, framework, controller, repository or
  design-pattern classes. Enumerations (for example PaymentState) are allowed.
- Do not create a class unless you can state its single responsibility.
- Money uses Decimal, never float.
- A wallet's available and held balances are computed from its ledger
  entries; they are never stored and overwritten.
- A payment has an idempotency key and a state. The states are Initiated,
  Rejected, FundsHeld, SentToBiller, Completed, Failed, Unknown and Refunded.
- Show attribute types and operation signatures.

Output:
1. Table: Class | Responsibility | Key data | Key operations | FRs covered
2. All relationships between the classes, with type (association,
   composition, inheritance) and multiplicity
3. Mermaid classDiagram code that renders on mermaid.live without errors
4. Assumptions you made
5. Any "Must" requirement your design does not cover, and questions you
   would ask the client
```
| # | Date | Author | Stage | Tool and model | Prompt | Summary of answer | Verdict and why |
|---|---|---|---|---|---|---|---|
| 9 | 2026-11-24 | Yara Ayman Mahran | DevOps (Docker) | ChatGPT (GPT-6) | **Context:** PayLink backend uses Python FastAPI, and Phase 1 requires a Docker setup. **Task:** Create a Dockerfile for a minimal FastAPI application. **Constraints:** Use Python 3.12 slim, install dependencies from requirements.txt, set a working directory, expose port 8000, and run the application using Uvicorn. Explain each instruction and provide the commands to build and run the image. | A Dockerfile using FROM, WORKDIR, COPY, RUN, EXPOSE and CMD, with explanations and commands to build the image and run a container. | **Accepted after testing.** The Docker image was successfully built, the container started successfully, and the FastAPI application was tested and accessed through the mapped port. |
| 10 | 2026-11-24 | Yara Ayman Mahran | Design (Use Case Diagram) | ChatGPT (GPT-6) | **Context:** PayLink is a bill-payment system with Customer, Agent, Admin, Support Employee, External Biller Systems and Notification Provider actors. The functional requirements FR-1 to FR-28 and the payment life cycle are provided in the project brief. **Task:** Generate and review a Mermaid flowchart representing the PayLink Use Case Diagram. **Constraints:** Place use cases inside the PayLink System boundary, connect actors to relevant use cases, use `<<include>>` for mandatory behavior and `<<extend>>` for conditional or optional behavior, and avoid unsupported functionality. **Follow-up:** Review the initial diagram against the functional requirements and correct questionable relationships. Make sure to distinguish between releasing held funds after a failed payment and requesting a refund for a completed payment. | The initial diagram contained 22 use cases and questionable relationships, including making notifications mandatory for every payment and using an unjustified `<<extend>>` relationship between Request Refund and Approve Refund Request. The revised diagram contains 30 use cases and separates payment failure handling, completed-payment refunds, notifications, agent commission and reconciliation activities. | **Fixed after review.** The initial relationships were reviewed and corrected against the project requirements and payment life cycle. Additional use cases were included to represent the required system activities more clearly. The final diagram should still be checked by the team before submission. |