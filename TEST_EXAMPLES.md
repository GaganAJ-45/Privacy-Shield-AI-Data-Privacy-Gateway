# Privacy Shield Manual Test Examples

These examples use fictional values only. Expected Gemini wording may vary; verify privacy properties, not exact prose. A result is not passed unless executed.

## Quick start

```powershell
docker compose --env-file .env.docker up -d --build
```

Open `http://localhost:5173`, register or sign in, open **AI Chat**, paste an example, submit it, inspect entity counts, open **Pipeline**, and use **Original**, **Redacted**, **AI response**, **Final response**, and **Compare**. UI inspection alone cannot prove what was sent to Gemini; use backend tests or mocked-provider assertions for that.

## Examples

Each case includes objective, copy-ready input, expected entities, redaction shape, response behavior, and pass criteria. Placeholder numbering is assigned by the current redactor and can vary with entity order.

### Basic PII detection

#### B01 — Person name
Objective: detect a person name.
```text
Please greet Ravi Kumar in the reply.
```
Expected: `PERSON: Ravi Kumar`; redaction contains `[PERSON_1]`; restoration replaces the token locally. Pass when the name is absent from the provider payload.

#### B02 — Email
```text
Send the receipt to demo.user@example.org.
```
Expected `EMAIL_ADDRESS` and `[EMAIL_1]`; punctuation remains and final restoration returns the email.

#### B03 — Phone
```text
Call +91 9876501234 about the fictional delivery.
```
Expected `IN_PHONE_NUMBER` (or `PHONE_NUMBER` when the generic recognizer wins), a phone placeholder, and local restoration.

#### B04 — IP address
```text
The test client connected from 192.0.2.44.
```
Expected `IP_ADDRESS`; the address is masked and restored locally.

#### B05 — Credit card
```text
The fictional test card 4111 1111 1111 1111 was declined.
```
Expected `CREDIT_CARD`; card digits never reach Gemini.

### Indian PII detection

#### I01 — PAN
```text
PAN for the sample applicant: ABCDE1234F.
```
Expected `IN_PAN` and `[PAN_1]`; final response restores it.

#### I02 — Aadhaar
```text
Verify sample Aadhaar 2345-6789-0124 for this test only.
```
Expected `IN_AADHAAR` only if checksum validation accepts it; invalid checksum values should not be treated as Aadhaar.

#### I03 — GSTIN
```text
The sample GSTIN is 27ABCDE1234F1Z5.
```
Expected `IN_GSTIN` when structure/checksum validation accepts it; otherwise record safe non-detection.

#### I04 — Phone formats
```text
Reach the fictional office at 9876501234 or +91-9876501234.
```
Expected one or two `IN_PHONE_NUMBER` detections; repeated values may be masked once.

#### I05 — Bank account context
```text
For the sample refund, bank account number 000123456789 is provided.
```
Expected `IN_BANK_ACCOUNT` and `[BANK_ACCOUNT_1]`; the context cue prevents ordinary-number matching.

### Financial information

#### F01 — Card and email
```text
Please confirm the fictional card 4111 1111 1111 1111 receipt at billing@example.org.
```
Expected `CREDIT_CARD` and `EMAIL_ADDRESS`, both masked and restored locally.

#### F02 — PAN and account
```text
PAN ABCDE1234F is linked to bank account 000123456789.
```
Expected `IN_PAN` and `IN_BANK_ACCOUNT`; mapping is never in the API response.

#### F03 — Invoice and price
```text
Invoice INV-7315 totals INR 2,450; contact finance@example.org for a copy.
```
Expected email only; invoice and price remain.

#### F04 — Repeated account
```text
Use bank account 000123456789 for the refund and confirm account 000123456789.
```
Expected safe handling of both occurrences with consistent restoration.

#### F05 — Ordinary numbers
```text
Order DEMO-7315, invoice 2026-0042, quantity 12, price 999.50.
```
Expected no financial PII or false phone detection.

### Multiple entities and matching

#### M01 — Name, email and phone
```text
Priya Sharma can be reached at priya.sharma@example.org or +91 9876501234.
```
Expected `PERSON`, `EMAIL_ADDRESS`, `IN_PHONE_NUMBER`; three masked entities.

#### M02 — Title and repeated name
```text
Mr. Arjun Kumar approved the request. Arjun Kumar will review it.
```
Expected repeated PERSON references with a stable match when confidence is sufficient.

#### M03 — Two people
```text
Arjun Kumar and Mira Shah will attend; email mira.shah@example.org.
```
Expected two distinct people and one email; no incorrect merge.

#### M04 — Initial ambiguity
```text
A. Kumar sent a note after Arjun Kumar's meeting.
```
Expected cautious possible match or separate IDs; ambiguous initials must not silently merge.

#### M05 — Long mixed message
```text
Customer Ravi Kumar (ravi@example.org, +91 9876501234) requested a refund for account 000123456789 and PAN ABCDE1234F. Repeat email ravi@example.org in the confirmation.
```
Expected PERSON, email, phone, account and PAN; repeated email is handled safely.

### Redaction and restoration

#### R01 — Token preservation
```text
Draft a greeting for Ravi Kumar at ravi@example.org.
```
Expected PERSON and email placeholders remain visible in the pre-restoration response and are replaced locally in the final response.

#### R02 — Formatting
```text
To: demo@example.org,
Please call +91 9876501234.
```
Pass when line breaks, comma and period are preserved after restoration.

#### R03 — Indian identifiers
```text
Sample PAN ABCDE1234F, Aadhaar 2345-6789-0124, account 000123456789.
```
Expected supported identifiers are independently masked; restoration never guesses missing values.

#### R04 — No placeholders
```text
Explain the difference between an invoice and a receipt.
```
Expected no detection, unchanged redacted text, and equivalent AI/final text.

#### R05 — Unknown token (backend test)
Input to restoration: `Hello [PERSON_99]` with mapping only for `[PERSON_1]`. Pass when it safely rejects the unknown token without guessing.

### Normal messages

#### N01
```text
Explain how a solar eclipse occurs in three short paragraphs.
```
Expected no entities and no fabricated placeholders.

#### N02
```text
Write a concise description of a reusable water bottle.
```
Expected normal completion with no PII.

#### N03
```text
Summarize order DEMO-48271 and suggest a polite status update.
```
Expected order ID remains and no false positive.

### Privacy validation and isolation

#### P01 — Provider payload (backend/mock)
Input: `Email demo@example.org to Ravi Kumar.` Pass when the mocked Gemini payload contains only sanitized text, never original values or mappings.

#### P02 — Independent requests
Submit `Ravi Kumar`, then `Mira Shah` in a new request. Pass when request two contains no request-one content.

#### P03 — Previous-message isolation (backend)
Send two unrelated messages. Pass when only the current sanitized message reaches the provider.

#### P04 — Fail closed (backend/mock)
Force detection, redaction or privacy validation failure. Pass when Gemini is not called and rejected intermediate output is not shown as final.

#### P05 — Saving and analytics
Process with saving disabled and inspect records as the test user. Pass when no conversation is saved and analytics contain only approved counts, outcome and timing.

### Real-world scenarios

#### W01 — Customer support
```text
Please update Ravi Kumar at ravi.kumar@example.org about order DEMO-7315.
```
Expected PERSON and email; order remains; reply restores placeholders locally.

#### W02 — Banking complaint
```text
Draft a complaint for sample bank account 000123456789 regarding a duplicate charge of INR 1,250.
```
Expected contextual account; amount remains.

#### W03 — Professional email
```text
Write an introduction for Dr. Mira Shah at mira.shah@example.org; call +91 9876501234 if needed.
```
Expected PERSON, email and phone.

#### W04 — HR communication
```text
Schedule an interview for Arjun Kumar (arjun.kumar@example.org) next Tuesday.
```
Expected PERSON and email; no merge with another Arjun without evidence.

#### W05 — Medical appointment
```text
Book a fictional appointment for Priya Sharma at priya@example.org, phone +91 9876501234.
```
Expected PERSON, email and phone; only sanitized text reaches Gemini.

#### W06 — Invoice processing
```text
Prepare a note for invoice INV-2026-0042 and send it to accounts@example.org; total is INR 8,450.
```
Expected email only; invoice and amount remain.

#### W07 — Job application
```text
Create a cover-letter outline for Neha Rao, neha.rao@example.org, PAN ABCDE1234F, and GSTIN 27ABCDE1234F1Z5.
```
Expected PERSON, email and supported identifiers when validation accepts them.

## Quick demo

Use B02, I01, M05, R02 and W01 for a presentation. These reference the examples above and are not duplicates.

## Coverage summary

| IDs | Category | Feature | Difficulty | Method |
|---|---|---|---|---|
| B01–B05 | Basic PII | Core entities | Easy | UI/backend |
| I01–I05 | Indian PII | PAN, Aadhaar, GSTIN, phone, account | Medium | UI/backend |
| F01–F05 | Financial | Cards, accounts, false positives | Medium | UI/backend |
| M01–M05 | Matching | Repeats, aliases, multiple people | Hard | UI/backend |
| R01–R05 | Redaction/restoration | Tokens and formatting | Hard | UI/backend |
| N01–N03 | Normal | No-PII behavior | Easy | UI |
| P01–P05 | Privacy | Isolation and fail-closed checks | Hard | Backend |
| W01–W07 | Real-world | Support, banking, HR, medical, invoices | Medium | UI/backend |

## Limitations

Detection is heuristic; format validation does not prove government registration or ownership. Checksum, phone and account context rules can produce safe non-detections or false positives. Counts can differ when overlapping/repeated spans are deduplicated. Use synthetic identifiers only. Frontend observation cannot prove provider privacy; use mocked Gemini assertions and automated backend tests.
