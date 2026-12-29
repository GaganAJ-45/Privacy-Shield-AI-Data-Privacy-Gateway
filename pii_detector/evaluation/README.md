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
  6–9 with adjacent cues such as WhatsApp, text, call or mobile. Handles
  country prefixes, spaces and hyphens. Checks ID and amount labels per number.
  Bare numbers without context are not treated as
  Indian mobile detections. This is not a subscriber or ownership check; other
  number formats such as landlines and short codes are outside this recognizer.
- **Indian bank account:** configurable by minimum/maximum digit count and
  context window; defaults are 9–18 digits and 48 characters. A nearby
  preceding cue (`bank account`, `account number`, `account no.`, or `A/C`) is
  required. Abbreviations including bank acct., acct number and A/C No. are
  supported. Account formats vary by bank, so this cannot universally validate
  an account or prove ownership. Context can still be ambiguous.

The custom recognizers use format and checksum checks only. They are not
government, telecom, or bank verification services. False positives remain
possible when ordinary data happens to match an identifier pattern, and
context rules can miss identifiers when users phrase messages differently.
Presidio scores are heuristic confidence scores, not calibrated probabilities.

PERSON detection supplements spaCy with contextual patterns for declarations,
signatures, titles, roles, initials and action verbs. A single full name can
anchor a later short reference. Shared first names are still sensitive and
the entity matcher decides separately whether to link identities.

## Tests and evaluation

Run the service tests and evaluation from the project root:

```powershell
.\venv\Scripts\python.exe manage.py test pii_detector
.\venv\Scripts\python.exe manage.py test reports
.\venv\Scripts\python.exe manage.py evaluate_pii
.\venv\Scripts\python.exe manage.py evaluate_pii --json
.\venv\Scripts\python.exe -m pii_detector.evaluation.evaluate
```

The original 14 messages and 50 new synthetic messages have manual labels.
Offsets are zero-based Python string indices with the end excluded. Label each
mention separately, excluding titles and surrounding punctuation. An order ID
is negative even near a phone cue. Malformed checksum examples are negatives.
Labels describe the intended category, independent of the detector's rules.

The evaluator validates every labelled substring before inference. It compares
exact `(entity_type, start, end)` tuples per message, counting each identical
prediction once. A wrong type or boundary produces both a miss and an extra
detection. Precision is TP / (TP + FP), recall is TP / (TP + FN), and F1 is
2 TP / (2 TP + FP + FN). Undefined ratios return zero. Overall scores use
pooled counts across categories (micro averaging). JSON ratios range from 0 to 1.
The report includes a UTC timestamp and flags categories with any FP or FN.
Evaluation is local and transient. Misses can only be measured against labels.

Baseline on 64 messages with 74 expected and 69 unique predicted entities:

| Measure | Result |
| --- | ---: |
| True positives | 67 |
| False positives | 2 |
| False negatives | 7 |
| Precision | 97.10% |
| Recall | 90.54% |
| F1 | 93.71% |

Using one-based dataset positions, PERSON misses occurred in samples 17, 18,
19 and 53, with an extra prediction in 15. Indian phone detection missed a
messaging cue in 27 and flagged an order ID in 57. Bank account detection
missed the abbreviated account cue in 45.

## Step 9.1 results

The original dataset and scoring code are unchanged. The 36 new synthetic
messages in `holdout.json` were manually labelled and frozen before tuning.
Their first evaluation was after the detector changes and regression tests.
No rules were adjusted using holdout results. SHA-256 digests:

- Original: `dcebf5646058662964643f62e412432077446f8c0863faad26517f3f242d6abb`
- Holdout: `0c57f1d96623235145ca5f9e456248ada8b49b5e15e0f445f361cbffb8a2a601`

Run the holdout independently from the project root:

```powershell
.\venv\Scripts\python.exe -c "from pathlib import Path; from pii_detector.evaluation.evaluate import evaluate; print(evaluate(Path('pii_detector/evaluation/holdout.json')))"
```

| Set | Expected | Detected | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original before | 74 | 69 | 67 | 2 | 7 | 97.10% | 90.54% | 93.71% |
| Original after | 74 | 74 | 74 | 0 | 0 | 100% | 100% | 100% |
| Holdout | 36 | 37 | 34 | 3 | 2 | 91.89% | 94.44% | 93.15% |

| Category | Original F1 before | Original F1 after | Holdout TP / expected | Holdout F1 |
| --- | ---: | ---: | ---: | ---: |
| PERSON | 80% | 100% | 13 / 15 | 83.87% |
| IN_PHONE_NUMBER | 88.89% | 100% | 7 / 7 | 100% |
| IN_BANK_ACCOUNT | 90.91% | 100% | 6 / 6 | 100% |
| EMAIL_ADDRESS | 100% | 100% | 3 / 3 | 100% |
| CREDIT_CARD, IN_PAN, IN_AADHAAR, IN_GSTIN, IP_ADDRESS (each) | 100% | 100% | 1 / 1 | 100% |
| PHONE_NUMBER | 100% | 100% | 0 / 0 | no examples |

All holdout errors were PERSON (81.25% precision, 86.67% recall). Sample 7
included a verb in [46,55) instead of [51,55). Sample 9 expanded [6,17)
to [6,35), overlapping a separately detected email. Each boundary error
counts once as FP and once as FN. Sample 28 misclassified an imperative at
[0,5). Overlaps can block downstream redaction. These metrics score detection
only. They do not measure identity linking, privacy leakage or end-to-end success.
Prioritize verb boundaries and conflicts between names and structured identifiers.
Use fresh unseen samples for the next evaluation, including general phone numbers.

This is a small synthetic smoke evaluation, not a claim of perfect real-world
accuracy. It does not represent diverse writing styles, noisy OCR, malformed
input, or the full distribution of valid identifiers and ordinary numeric
data. Expand the labelled set with reviewed, privacy-safe samples before using
these metrics to make production accuracy claims.
