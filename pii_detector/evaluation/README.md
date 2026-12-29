# PII detector evaluation and supported identifiers

## Supported categories

The local Presidio analyzer supports the Phase 4 categories `PERSON`,
`EMAIL_ADDRESS`, `PHONE_NUMBER`, `IP_ADDRESS`, and `CREDIT_CARD`, plus these
India-focused categories:

- `IN_PAN`
- `IN_AADHAAR`
- `IN_GSTIN`
- `IN_PHONE_NUMBER`
- `IN_BANK_ACCOUNT`

Detection runs in the Django backend with the installed spaCy English model.
The service does not persist messages, and its code does not log message text
or identifier values. Evaluation output contains aggregate counts only.

## Validation rules and limits

- **PAN:** accepts the 10-character shape of five letters, four digits, and a
  final letter, with alphanumeric boundaries. This format check does not
  establish that a PAN was issued or belongs to anyone.
- **Aadhaar:** accepts 12 digits either contiguous or grouped as `4 4 4` with
  spaces or hyphens. It requires a first digit from 2 through 9 and a valid
  Verhoeff checksum. A matching shape and checksum do not verify issuance,
  validity, ownership, or government records. The returned detection value
  contains the matched span for the caller; callers must handle it as sensitive
  data and must not persist or log it.
- **GSTIN:** checks the 15-character structure and standard base-36 checksum.
  It does not query GST records, so a format-valid value is not proof of
  registration or authenticity.
- **Indian phone:** identifies 10-digit mobile-shaped numbers beginning with
  6–9 when nearby text includes phone, mobile, call, contact, telephone, cell,
  or “reach me”. Country-prefixed forms `+91` and `91` are accepted with common
  space or hyphen separators. Bare numbers without context are not treated as
  Indian mobile detections. This is not a subscriber or ownership check; other
  number formats such as landlines and short codes are outside this recognizer.
- **Indian bank account:** configurable by minimum/maximum digit count and
  context window; defaults are 9–18 digits and 48 characters. A nearby
  preceding cue (`bank account`, `account number`, `account no.`, or `A/C`) is
  required. Account formats vary by bank, so this cannot universally validate
  an account or prove ownership. Context can still be ambiguous.

The custom recognizers use format and checksum checks only. They are not
government, telecom, or bank verification services. False positives remain
possible when ordinary data happens to match an identifier pattern, and
context rules can miss identifiers when users phrase messages differently.
Presidio scores are heuristic confidence scores, not calibrated probabilities.

PERSON detection also supplements spaCy with narrow local patterns for names
following “my name is” and titles such as Mr., Ms., Dr., and Prof. Repeated
full names are matched exactly. A first-name reference is added only when one
full-name candidate appears more than once and the short reference follows a
limited cue such as “to” or “for”. This improves the tested sample but does not
identify every name or guarantee that two mentions belong to the same person.

## Tests and evaluation

Run the service tests and evaluation from the project root:

```powershell
.\venv\Scripts\python.exe manage.py test pii_detector
.\venv\Scripts\python.exe -m pii_detector.evaluation.evaluate
```

The evaluator compares exact `(entity_type, start, end)` tuples over the
synthetic labelled dataset in `dataset.json`. The latest run on 14 messages
reported:

| Measure | Result |
| --- | ---: |
| True positives | 16 |
| False positives | 0 |
| False negatives | 0 |
| Precision | 1.000 |
| Recall | 1.000 |
| F1 | 1.000 |

This is a small synthetic smoke evaluation, not a claim of perfect real-world
accuracy. It does not represent diverse writing styles, noisy OCR, malformed
input, or the full distribution of valid identifiers and ordinary numeric
data. Expand the labelled set with reviewed, privacy-safe samples before using
these metrics to make production accuracy claims.
