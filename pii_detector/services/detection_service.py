"""Local PII detection powered by Microsoft Presidio and spaCy.

The service never logs the input text and does not persist it. Presidio results
are converted to a small, stable structure for callers in other applications.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

import tldextract
from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import NlpEngineProvider
from pii_detector.recognizers.indian import get_indian_recognizers

SUPPORTED_ENTITY_TYPES = (
    "PERSON",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "IP_ADDRESS",
    "CREDIT_CARD",
    "IN_PAN",
    "IN_AADHAAR",
    "IN_GSTIN",
    "IN_PHONE_NUMBER",
    "IN_BANK_ACCOUNT",
)
LANGUAGE = "en"
_NAME_WORD = r"[A-Z][A-Za-z'’\-]*"
_FULL_NAME = rf"{_NAME_WORD}(?:\s+{_NAME_WORD}){{1,2}}"
_CONTEXTUAL_NAME_PATTERNS = (
    re.compile(rf"(?i:\bmy\s+name\s+is)\s+(?:(?i:mr|mrs|ms|dr|prof)\.?\s+)?(?P<person>{_FULL_NAME})"),
    re.compile(rf"(?i:\b(?:mr|mrs|ms|dr|prof)\.?)\s+(?P<person>{_FULL_NAME})"),
)

# Presidio's email recognizer uses tldextract. Disable its public suffix list
# download so analysis remains local and works in offline environments.
tldextract.extract = tldextract.TLDExtract(suffix_list_urls=())


@lru_cache(maxsize=1)
def _get_analyzer() -> AnalyzerEngine:
    """Build the local English analyzer once, loading the small spaCy model."""
    configuration = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": LANGUAGE, "model_name": "en_core_web_sm"}],
    }
    nlp_engine = NlpEngineProvider(nlp_configuration=configuration).create_engine()
    analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=[LANGUAGE])
    for recognizer in get_indian_recognizers():
        analyzer.registry.add_recognizer(recognizer)
    return analyzer


def detect_pii(text: str) -> list[dict[str, Any]]:
    """Detect supported PII in ``text`` and return sorted span results.

    Empty and whitespace-only strings return an empty list. Non-string inputs
    raise ``TypeError``. Start and end offsets use Python string indices, with
    an exclusive end offset, matching Presidio's result convention.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not text.strip():
        return []

    results = _get_analyzer().analyze(
        text=text,
        entities=list(SUPPORTED_ENTITY_TYPES),
        language=LANGUAGE,
    )
    india_specific_spans = {
        (result.start, result.end)
        for result in results
        if result.entity_type in {"IN_PHONE_NUMBER", "IN_BANK_ACCOUNT"}
    }
    indian_identifier_spans = {
        (result.start, result.end)
        for result in results
        if result.entity_type in {"IN_PAN", "IN_AADHAAR", "IN_GSTIN"}
    }
    detections = [
        {
            "entity_type": result.entity_type,
            "value": text[result.start : result.end],
            "start": result.start,
            "end": result.end,
            "score": round(float(result.score), 4),
        }
        for result in results
        if not (
            result.entity_type == "PERSON"
            and _is_identifier_label_or_mixed_identifier(text[result.start : result.end])
        )
        if not (
            result.entity_type == "PERSON"
            and any(result.start < end and start < result.end for start, end in indian_identifier_spans)
        )
        if not (
            result.entity_type == "PHONE_NUMBER"
            and any(result.start < end and start < result.end for start, end in india_specific_spans)
        )
        if not (
            result.entity_type == "PHONE_NUMBER"
            and _is_ambiguous_indian_mobile(text[result.start : result.end])
            and not any(result.start < end and start < result.end for start, end in india_specific_spans)
        )
    ]
    detections = _add_contextual_person_mentions(text, detections)
    return sorted(detections, key=lambda item: (item["start"], item["end"], item["entity_type"]))


def _add_contextual_person_mentions(
    text: str,
    detections: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Add conservative local PERSON spans anchored by an explicit name/title.

    This supplements spaCy for names its small English model misses. Full-name
    repetitions are added only after an explicit "my name is" or honorific
    anchor (or a full-name NER result). First-name references are added only
    when one full name is present at least twice and the reference follows a
    limited relationship preposition, such as "send it to Arjun".
    """
    combined = list(detections)
    anchors: dict[str, str] = {}

    for detection in detections:
        if detection.get("entity_type") == "PERSON":
            value = detection.get("value")
            if isinstance(value, str) and len(_name_words(value)) >= 2:
                anchors.setdefault(_normalize_name_candidate(value), value)

    for pattern in _CONTEXTUAL_NAME_PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span("person")
            value = match.group("person")
            if len(_name_words(value)) < 2:
                continue
            anchors.setdefault(_normalize_name_candidate(value), value)
            _append_person_span(combined, text, start, end, score=0.92)

    if not anchors:
        return combined

    full_name_occurrences: dict[str, list[tuple[int, int]]] = {}
    for normalized, value in anchors.items():
        words = _name_words(value)
        expression = r"(?<!\w)" + r"\s+".join(re.escape(word) for word in words) + r"(?!\w)"
        occurrences = [match.span() for match in re.finditer(expression, text, flags=re.IGNORECASE)]
        full_name_occurrences[normalized] = occurrences
        score = 0.92 if len(occurrences) > 1 else 0.88
        for start, end in occurrences:
            _append_person_span(combined, text, start, end, score=score)

    # First-name matching is intentionally narrow. If there are multiple full
    # name candidates, or only one full-name occurrence, leave the reference
    # unresolved for the entity matcher instead of guessing an identity.
    if len(anchors) == 1:
        normalized, value = next(iter(anchors.items()))
        words = _name_words(value)
        if len(full_name_occurrences.get(normalized, [])) > 1:
            first_name = words[0]
            reference_pattern = re.compile(
                rf"(?i:\b(?:to|for|with|from)\s+)(?P<person>{re.escape(first_name)})(?!\w)"
            )
            for match in reference_pattern.finditer(text):
                _append_person_span(combined, text, *match.span("person"), score=0.86)

    return combined


def _name_words(value: str) -> list[str]:
    return re.findall(r"[A-Z][A-Za-z'’\-]*", value)


def _normalize_name_candidate(value: str) -> str:
    return " ".join(_name_words(value)).casefold()


def _append_person_span(
    detections: list[dict[str, Any]],
    text: str,
    start: int,
    end: int,
    *,
    score: float,
) -> None:
    """Add a non-overlapping PERSON span without replacing other recognizers."""
    for detection in detections:
        existing_start, existing_end = detection.get("start"), detection.get("end")
        if not isinstance(existing_start, int) or not isinstance(existing_end, int):
            continue
        if start < existing_end and existing_start < end:
            return
    value = text[start:end]
    detections.append({
        "entity_type": "PERSON",
        "value": value,
        "start": start,
        "end": end,
        "score": score,
    })


def _is_ambiguous_indian_mobile(value: str) -> bool:
    """Identify Indian-mobile-shaped generic phone matches needing context."""
    digits = re.sub(r"\D", "", value)
    if len(digits) == 10:
        return digits[0] in "6789"
    return len(digits) == 12 and digits.startswith("91") and digits[2] in "6789"


def _is_identifier_label_or_mixed_identifier(value: str) -> bool:
    """Filter NER spans that are identifier labels or alphanumeric ID tokens."""
    normalized = value.strip().upper()
    return normalized in {"PAN", "AADHAAR", "ADHAAR", "GSTIN"} or any(character.isdigit() for character in normalized)
