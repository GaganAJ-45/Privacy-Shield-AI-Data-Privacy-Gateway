# Local person entity matching

`entity_matcher.services.entity_matching_service.match_person_entities()`
accepts the detection dictionaries returned by
`pii_detector.services.detection_service.detect_pii()`. It selects only
`PERSON` results, preserves each original span and name, and returns enriched
in-memory records for later processing. It does not change the message, write
to the database, log names, or call an external service.

## Matching behavior

Names are Unicode-normalized, case-folded, stripped of common leading titles
(`Mr.`, `Mrs.`, `Ms.`, `Dr.`, and `Prof.`), tokenized, and normalized for
whitespace and punctuation. RapidFuzz `fuzz.ratio` provides a similarity score.
Similarity is only one signal: automatic fuzzy merges also require compatible
name structure, an exact surname, and a unique reciprocal high-confidence
candidate. Similar full names with different surnames remain separate and are
returned as review candidates.

Exact normalized full names share an ID. A first-name-only mention shares an
ID only when exactly one full-name identity with that first name has already
appeared in the message. If multiple people have that first name, or the short
mention appears first, it gets its own ID and lists candidates for review.
Initials and abbreviations such as
`A. Kumar` are never automatically merged; matching full-name candidates are
listed for human review. Unknown names receive separate IDs. IDs are assigned
deterministically in order of each identity's first occurrence and are scoped
to one call only.

The result records include `original_name`, `normalized_name`, `entity_id`,
`confidence`, `matching_level`, `matching_reason`, `start`, `end`, and
`possible_matches`. High-confidence records share IDs. Medium-confidence
records retain separate IDs and include candidate IDs plus RapidFuzz
similarity scores. Low-confidence records remain separate.

## Thresholds

Defaults are configured by `MatchingThresholds`:

- High confidence: `0.92`
- Review candidate: `0.72`

Pass a custom object to adjust them:

```python
from entity_matcher.services.entity_matching_service import (
    MatchingThresholds,
    match_person_entities,
)

results = match_person_entities(
    detections,
    thresholds=MatchingThresholds(high_confidence=0.95, review_confidence=0.75),
)
```

Threshold changes do not remove the structural safeguards: different surnames
are not automatically merged, and initials are always review-only.

## Example

Input detection results (synthetic names):

```python
[
    {"entity_type": "PERSON", "value": "Arjun Kumar", "start": 0, "end": 11},
    {"entity_type": "PERSON", "value": "Arjun", "start": 25, "end": 30},
    {"entity_type": "PERSON", "value": "A. Kumar", "start": 42, "end": 50},
]
```

The full name and unique first-name reference share `PERSON_1`. The initial
form has a separate ID and a medium-confidence candidate link:

```json
[
  {"original_name": "Arjun Kumar", "normalized_name": "arjun kumar", "entity_id": "PERSON_1", "matching_level": "low", "matching_reason": "no sufficiently similar full-name candidate; assigned a separate ID", "start": 0, "end": 11, "possible_matches": []},
  {"original_name": "Arjun", "normalized_name": "arjun", "entity_id": "PERSON_1", "matching_level": "high", "matching_reason": "unique first-name reference in this message", "start": 25, "end": 30, "possible_matches": []},
  {"original_name": "A. Kumar", "normalized_name": "a kumar", "entity_id": "PERSON_2", "matching_level": "medium", "matching_reason": "initial or abbreviated name; review before merging", "start": 42, "end": 50, "possible_matches": [{"entity_id": "PERSON_1", "normalized_name": "arjun kumar", "similarity": 0.7778, "reason": "initials align with this full name"}]}
]
```

## Limitations and false-positive risks

Names alone cannot prove identity. Two people can share a full name, first
name, or initials; nicknames, transliterations, reordered names, multi-part
surnames, and OCR errors may not be linked. Fuzzy similarity can surface a
review candidate but never overrides a surname conflict or ambiguity gate.
Even exact repeated names are treated as one identity within a message, which
may be wrong when two people share that exact name. IDs are temporary and
should not be treated as durable identities across messages or sessions.

## Run tests

```powershell
.\venv\Scripts\python.exe manage.py test entity_matcher
```
