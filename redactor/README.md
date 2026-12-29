# Local redaction service

The reusable service is
`redactor.services.redaction_service.redact_message()`. It accepts the original
message, span-based results from `pii_detector.services.detection_service`,
and optionally Phase 6 results from
`entity_matcher.services.entity_matching_service.match_person_entities()`.
If PERSON matches are omitted, the local Phase 6 matcher runs automatically.

```python
from pii_detector.services.detection_service import detect_pii
from redactor.services.redaction_service import redact_message

message = "Arjun Kumar can be reached at arjun@example.test."
detections = detect_pii(message)
result = redact_message(message, detections)
```

All operations are local and request-scoped. The service does not mutate the
input message, write to SQLite or files, log original values, or call an
external service. Keep `placeholder_mapping` inside trusted backend code; do
not send it to frontend JavaScript or expose it to clients unnecessarily.
The returned mapping is an in-memory restoration aid. For repeated aliases of
one confidently matched person, the mapping value is the original name from
the first occurrence; restoring the placeholder therefore uses that
canonical first-seen spelling.

## Placeholder naming

| Detected entity | Placeholder |
| --- | --- |
| `PERSON` | `[PERSON_n]` |
| `EMAIL_ADDRESS` | `[EMAIL_n]` |
| `PHONE_NUMBER`, `IN_PHONE_NUMBER` | `[PHONE_n]` |
| `IN_PAN` | `[PAN_n]` |
| `IN_AADHAAR` | `[AADHAAR_n]` |
| `IN_GSTIN` | `[GSTIN_n]` |
| `IN_BANK_ACCOUNT` | `[BANK_ACCOUNT_n]` |
| `CREDIT_CARD` | `[CARD_n]` |
| `IP_ADDRESS` | `[IP_n]` |

Numbering is assigned in message order and isolated to each call. Repeated
non-person values with the same normalized spelling share a placeholder.
PERSON mentions share a placeholder only when Phase 6 supplies a high
confidence identity group. Medium-confidence suggestions stay separate for
review. Exact normalized PERSON names also share a placeholder when no match
records are supplied.

## Position and validation behavior

The service validates integer start/end offsets, the exclusive end bound, and
that each supplied detection value matches the source slice. Replacements are
applied from right to left. Exact duplicate detections are applied once;
partial overlaps or conflicting same-span detections fail closed rather than
choosing one identity or corrupting the message. Existing placeholder-shaped
text in the original message is skipped when allocating new tokens.

After replacement, validation checks each token at its shifted span, verifies
that untouched message sections are unchanged, and verifies placeholder
format and occurrence counts. A successful result has `redaction_success=True`
and a `redaction_metadata` object containing entity/placeholder counts only.
Metadata never includes original PII.

Invalid detections raise `RedactionValidationError`. Its `.result` property
contains `redaction_success=False`, safe validation errors, no partial
redacted message, and an empty mapping. The exception text does not include
original values. Callers must stop processing on this exception.

Validation only checks the detections supplied to the service. It does not
prove that the detector found every PII span, and it is not a guarantee that a
redacted message is safe to send to a future external system.

## Tests

```powershell
.\venv\Scripts\python.exe manage.py test redactor
```
