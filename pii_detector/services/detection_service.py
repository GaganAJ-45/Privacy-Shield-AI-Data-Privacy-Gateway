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
_WORD = r"[A-Z][a-zA-Z]+(?:['\u2019-][a-zA-Z]+)*"
_PART = rf"(?:{_WORD}|[A-Z]\.(?=[ \t])|[A-Z])"
_FULL_NAME = rf"{_PART}(?:[ \t]+{_PART}){{1,2}}(?![\w@-])"
_TITLE = r"(?i:\b(?:mr|mrs|ms|dr|prof)\.?)"
_IDENTITY = (
    r"(?i:\b(?:my name is|(?:the )?(?:applicant|customer|user|beneficiary|employee)"
    r"(?:\s+name)?(?:\s+is)?|signed(?:\s+the\s+\w+)?\s+(?:as|by)))\s*:?[ \t]+"
)
_CONTEXTUAL_NAME_PATTERNS = (
    re.compile(rf"{_IDENTITY}(?:{_TITLE}\s+)?(?P<person>{_FULL_NAME})"),
    re.compile(rf"{_TITLE}\s+(?P<person>{_FULL_NAME})"),
    re.compile(rf"(?i:\b(?:contact|inform|notify|ask|invite|email|call))\s+(?P<person>{_FULL_NAME})"),
    re.compile(rf"(?<![\w@])(?P<person>{_FULL_NAME})(?=\s+(?:signed|submitted|requested|applied|called|approved|logged)\b)"),
    # Lowercase words need an explicit declaration and a clear end boundary.
    re.compile(
        r"(?i:\b(?:my name is|(?:the )?applicant is|signed(?:\s+the\s+\w+)?\s+(?:as|by)))"
        r"[ \t]+(?P<person>[a-z]{2,}(?:[ \t]+[a-z]{2,}){1,2}?)"
        r"(?=$|[.,;:!?\n]|\s+(?:and|from|on|at|for|with)\b)"
    ),
)
_NON_NAME_WORDS = frozenset(
    "please kindly the this that your our my an is not still pending waiting available "
    "unknown missing required customer service support team office bank account number "
    "contact mobile phone email order invoice application report request update send help "
    "assigned under review approved rejected processing ready user applicant".split()
)
_REFERENCE = re.compile(
    r"(?i:\b(?:to|for|with|from|ask|inform|notify|contact|call|email|tell|invite))"
    r"[ \t]+(?P<person>[A-Za-z][A-Za-z'\u2019-]+)(?![\w@-])"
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
    """Find name mentions locally. Only the entity matcher assigns identities."""
    combined = []
    for item in detections:
        if item["entity_type"] == "PERSON":
            value = item["value"]
            following = text[item["end"]:]
            if value.casefold() in {"please", "kindly"} and re.match(r"\s+[a-z]", following):
                continue
            # Keep sentence punctuation outside trailing initials when spaCy
            # consumes it. Internal dotted initials retain their original spans.
            if re.search(r"\s[A-Z]\.$", value) and re.match(r"\s*(?:$|[A-Z])", following):
                item = {**item, "value": value[:-1], "end": item["end"] - 1}
        combined.append(item)
    for pattern in _CONTEXTUAL_NAME_PATTERNS:
        for match in pattern.finditer(text):
            words = match["person"].casefold().split()
            if _NON_NAME_WORDS.intersection(words) or not any(len(w.strip(".")) > 1 for w in words):
                continue
            _append_person_span(combined, text, *match.span("person"), score=0.90)

    # Recover exact repetitions with original offsets, even before the anchor.
    anchors = {
        tuple(item["value"].split()) for item in combined
        if item["entity_type"] == "PERSON" and len(item["value"].split()) >= 2
    }
    for words in sorted(anchors):
        expression = r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)"
        for match in re.finditer(expression, text, re.I):
            _append_person_span(combined, text, *match.span(), score=0.90)

    # Ambiguous first names still need protection. The matcher keeps them separate.
    first_names = {words[0].casefold() for words in anchors if len(words[0].strip(".")) > 1}
    for match in _REFERENCE.finditer(text):
        if match["person"].casefold() in first_names:
            _append_person_span(combined, text, *match.span("person"), score=0.86)
    return combined


def _append_person_span(
    detections: list[dict[str, Any]], text: str, start: int, end: int, *, score: float
) -> None:
    """Expand partial NER names only when fully contained in a stronger span."""
    overlaps = [d for d in detections if start < d["end"] and d["start"] < end]
    if any(d["entity_type"] != "PERSON" or d["start"] < start or d["end"] > end
           or (d["start"], d["end"]) == (start, end) for d in overlaps):
        return
    for item in overlaps:
        detections.remove(item)
    detections.append({
        "entity_type": "PERSON", "value": text[start:end],
        "start": start, "end": end, "score": score,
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
