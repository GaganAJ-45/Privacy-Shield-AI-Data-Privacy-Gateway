"""Local span-based redaction for PII detections.

Original values and restoration mappings remain in memory and are never
logged or persisted by this service. Validation covers supplied detections;
it does not guarantee that the detector found every sensitive value.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from entity_matcher.services.entity_matching_service import match_person_entities, normalize_name
from privacy_shield.exceptions import EntityMatchingError
from privacy_shield.processing_trace import processing_stage

ENTITY_PLACEHOLDERS = {
    "PERSON": "PERSON",
    "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE",
    "IN_PHONE_NUMBER": "PHONE",
    "IN_PAN": "PAN",
    "IN_AADHAAR": "AADHAAR",
    "IN_GSTIN": "GSTIN",
    "IN_BANK_ACCOUNT": "BANK_ACCOUNT",
    "CREDIT_CARD": "CARD",
    "IP_ADDRESS": "IP",
}
_PLACEHOLDER_RE = re.compile(
    r"^\[(?:PERSON|EMAIL|PHONE|PAN|AADHAAR|GSTIN|BANK_ACCOUNT|CARD|IP)_\d+\]$"
)


@dataclass(frozen=True)
class _Span:
    entity_type: str
    placeholder_type: str
    start: int
    end: int
    original: str
    identity_key: tuple[Any, ...]


class RedactionValidationError(ValueError):
    """Safe failure for rejected redactions; ``result`` contains no partial output."""

    def __init__(self, validation_errors: list[str], input_span_count: int):
        self.result = _failure_result(validation_errors, input_span_count)
        super().__init__("Redaction validation failed; the result was rejected.")


def redact_message(
    original_message: str,
    detections: Sequence[Mapping[str, Any]],
    entity_matches: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Redact validated detector spans and return an in-memory mapping.

    ``entity_matches`` may be the output of Phase 6's
    ``match_person_entities``. When omitted, this service invokes that local
    matcher for PERSON detections. Only high-confidence identity groups share
    PERSON placeholders; medium-confidence suggestions remain separate.

    Invalid or conflicting spans raise :class:`RedactionValidationError`.
    Its ``result`` property contains a failure-shaped result with no partial
    redacted text or restoration mapping.
    """
    if not isinstance(original_message, str):
        raise TypeError("original_message must be a string")
    if isinstance(detections, (str, bytes)) or not isinstance(detections, Sequence):
        raise TypeError("detections must be a sequence of detection mappings")

    raw_items = list(detections)
    spans = _validate_and_prepare_spans(original_message, raw_items)
    if entity_matches is None:
        try:
            with processing_stage("entity_matching"):
                entity_matches = match_person_entities(raw_items)
        except Exception:
            raise EntityMatchingError() from None
    elif isinstance(entity_matches, (str, bytes)) or not isinstance(entity_matches, Sequence):
        raise TypeError("entity_matches must be a sequence of matching records")

    matches_by_span, high_confidence_ids = _prepare_entity_matches(entity_matches)
    spans = [
        _Span(
            span.entity_type,
            span.placeholder_type,
            span.start,
            span.end,
            span.original,
            _identity_key(span, matches_by_span, high_confidence_ids),
        )
        for span in spans
    ]
    spans = _deduplicate_exact_spans(spans, len(raw_items))
    _ensure_non_overlapping(spans, len(raw_items))

    placeholder_mapping: dict[str, str] = {}
    token_for_identity: dict[tuple[Any, ...], str] = {}
    placeholder_occurrences: Counter[str] = Counter()
    category_counters: Counter[str] = Counter()
    assigned: list[tuple[_Span, str]] = []

    for span in spans:
        token = token_for_identity.get(span.identity_key)
        if token is None:
            while True:
                category_counters[span.placeholder_type] += 1
                token = f"[{span.placeholder_type}_{category_counters[span.placeholder_type]}]"
                if token not in original_message and token not in placeholder_mapping:
                    break
            token_for_identity[span.identity_key] = token
            placeholder_mapping[token] = span.original
        placeholder_occurrences[token] += 1
        assigned.append((span, token))

    redacted_message = original_message
    for span, token in reversed(assigned):
        redacted_message = redacted_message[: span.start] + token + redacted_message[span.end :]

    errors = _validate_redacted_result(original_message, redacted_message, assigned, placeholder_mapping, placeholder_occurrences)
    if errors:
        raise RedactionValidationError(errors, len(raw_items))

    entity_counts = Counter(span.entity_type for span, _ in assigned)
    return {
        "redacted_message": redacted_message,
        "placeholder_mapping": placeholder_mapping,
        "redaction_count": len(assigned),
        "redaction_success": True,
        "validation_errors": [],
        "redaction_metadata": {
            "validated": True,
            "validated_span_count": len(assigned),
            "entity_counts": dict(sorted(entity_counts.items())),
            "placeholder_occurrence_counts": dict(sorted(placeholder_occurrences.items())),
            "validation_scope": "supplied detections only",
        },
    }


def _validate_and_prepare_spans(message: str, detections: list[Any]) -> list[_Span]:
    spans = []
    for detection in detections:
        if not isinstance(detection, Mapping):
            raise RedactionValidationError(["A detection record is invalid."], len(detections))
        entity_type = detection.get("entity_type")
        placeholder_type = ENTITY_PLACEHOLDERS.get(entity_type)
        value = detection.get("value")
        start = detection.get("start")
        end = detection.get("end")
        if placeholder_type is None:
            raise RedactionValidationError(["A detected entity type is not supported."], len(detections))
        if not isinstance(value, str):
            raise RedactionValidationError(["A detected span has an invalid value."], len(detections))
        if (
            isinstance(start, bool)
            or isinstance(end, bool)
            or not isinstance(start, int)
            or not isinstance(end, int)
            or start < 0
            or end <= start
            or end > len(message)
        ):
            raise RedactionValidationError(["A detected span is outside the message bounds."], len(detections))
        original = message[start:end]
        if original != value:
            raise RedactionValidationError(["A detected span does not match its source text."], len(detections))
        spans.append(_Span(entity_type, placeholder_type, start, end, original, ()))
    return sorted(spans, key=lambda item: (item.start, item.end, item.entity_type))


def _prepare_entity_matches(
    entity_matches: Sequence[Mapping[str, Any]],
) -> tuple[dict[tuple[int, int], Mapping[str, Any]], set[str]]:
    matches_by_span: dict[tuple[int, int], Mapping[str, Any]] = {}
    high_confidence_ids: set[str] = set()
    for item in entity_matches:
        if not isinstance(item, Mapping):
            raise TypeError("each entity match must be a mapping")
        if item.get("entity_type") != "PERSON":
            continue
        start, end = item.get("start"), item.get("end")
        entity_id = item.get("entity_id")
        if not isinstance(start, int) or isinstance(start, bool) or not isinstance(end, int) or isinstance(end, bool):
            continue
        if not isinstance(entity_id, str) or not entity_id:
            continue
        key = (start, end)
        previous = matches_by_span.get(key)
        if previous and previous.get("entity_id") != entity_id:
            raise RedactionValidationError(["PERSON match records conflict for a detected span."], len(entity_matches))
        matches_by_span[key] = item
        if item.get("matching_level") == "high":
            high_confidence_ids.add(entity_id)
    return matches_by_span, high_confidence_ids


def _identity_key(
    span: _Span,
    matches_by_span: Mapping[tuple[int, int], Mapping[str, Any]],
    high_confidence_ids: set[str],
) -> tuple[Any, ...]:
    if span.entity_type == "PERSON":
        match = matches_by_span.get((span.start, span.end))
        entity_id = match.get("entity_id") if match else None
        if isinstance(entity_id, str) and entity_id in high_confidence_ids:
            return ("PERSON_ENTITY", entity_id)
        if match and match.get("matching_level") == "medium":
            # A possible match is deliberately occurrence-specific until reviewed.
            return ("PERSON_REVIEW", span.start, span.end)
        if match and match.get("matching_level") == "low":
            return ("PERSON_LOW", span.start, span.end)
        return ("PERSON_EXACT", normalize_name(span.original))
    normalized_value = " ".join(span.original.casefold().split())
    return (span.placeholder_type, normalized_value)


def _deduplicate_exact_spans(spans: list[_Span], input_span_count: int) -> list[_Span]:
    unique: list[_Span] = []
    by_bounds: dict[tuple[int, int], _Span] = {}
    for span in spans:
        bounds = (span.start, span.end)
        previous = by_bounds.get(bounds)
        if previous is None:
            by_bounds[bounds] = span
            unique.append(span)
            continue
        if previous.placeholder_type != span.placeholder_type or previous.identity_key != span.identity_key:
            raise RedactionValidationError(["Conflicting detections overlap at the same span."], input_span_count)
        # PHONE_NUMBER and IN_PHONE_NUMBER share a placeholder family. Exact
        # duplicate recognizer output is applied only once.
    return unique


def _ensure_non_overlapping(spans: list[_Span], input_span_count: int) -> None:
    previous: _Span | None = None
    for span in spans:
        if previous and span.start < previous.end:
            raise RedactionValidationError(["Detected spans overlap; the message was not redacted."], input_span_count)
        previous = span


def _validate_redacted_result(
    original_message: str,
    redacted_message: str,
    assigned: list[tuple[_Span, str]],
    mapping: Mapping[str, str],
    placeholder_occurrences: Mapping[str, int],
) -> list[str]:
    errors: list[str] = []
    if len(mapping) != len(set(mapping)):
        errors.append("Placeholder tokens are not unique.")
    if not all(_PLACEHOLDER_RE.fullmatch(token) for token in mapping):
        errors.append("A placeholder token has an invalid format.")

    # Validate each replacement at its shifted output position and confirm
    # untouched message sections stayed byte-for-character identical.
    output_parts = []
    source_cursor = 0
    output_cursor = 0
    for span, token in assigned:
        untouched = original_message[source_cursor : span.start]
        output_parts.append(untouched)
        output_cursor += len(untouched)
        if redacted_message[output_cursor : output_cursor + len(token)] != token:
            errors.append("A detected span was not replaced at its expected position.")
            return errors
        output_parts.append(token)
        output_cursor += len(token)
        source_cursor = span.end
    output_parts.append(original_message[source_cursor:])
    if "".join(output_parts) != redacted_message:
        errors.append("Unredacted message content changed during replacement.")
    for token, expected_count in placeholder_occurrences.items():
        if redacted_message.count(token) != expected_count:
            errors.append("A placeholder occurrence count is invalid.")
    if len(assigned) != sum(placeholder_occurrences.values()):
        errors.append("Not all validated detections were replaced.")
    return errors


def _failure_result(validation_errors: list[str], input_span_count: int) -> dict[str, Any]:
    """Build a safe failure response without partial text or original values."""
    return {
        "redacted_message": None,
        "placeholder_mapping": {},
        "redaction_count": 0,
        "redaction_success": False,
        "validation_errors": list(validation_errors),
        "redaction_metadata": {
            "validated": False,
            "validated_span_count": 0,
            "rejected_detection_count": input_span_count,
            "entity_counts": {},
            "placeholder_occurrence_counts": {},
            "validation_scope": "supplied detections only",
        },
    }
