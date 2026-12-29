"""Presidio recognizers for Indian-format identifiers and phone numbers.

These checks validate local syntax/check digits only. They do not contact
government, telecom, or financial institution records.
"""

from __future__ import annotations

import re

from presidio_analyzer import Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.nlp_engine import NlpArtifacts

_PAN_RE = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]", re.IGNORECASE)
_AADHAAR_RE = re.compile(r"(?:[2-9][0-9]{11}|[2-9][0-9]{3} [0-9]{4} [0-9]{4}|[2-9][0-9]{3}-[0-9]{4}-[0-9]{4})")
_GSTIN_RE = re.compile(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]", re.IGNORECASE)
_INDIAN_PHONE_RE = re.compile(
    r"(?<![\w+])(?:\+91[ -]?|91[ -])?[6-9](?:[ -]?[0-9]){9}(?!\w)"
)
_BANK_NUMBER_RE = re.compile(r"(?<![0-9])[0-9](?:[ -]?[0-9]){8,17}(?![0-9])")

_VERHOEFF_MUL = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_PERM = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


def _valid_verhoeff(number: str) -> bool:
    checksum = 0
    for position, character in enumerate(reversed(number)):
        checksum = _VERHOEFF_MUL[checksum][_VERHOEFF_PERM[position % 8][int(character)]]
    return checksum == 0


def _valid_aadhaar(value: str) -> bool:
    digits = re.sub(r"[ -]", "", value)
    return len(digits) == 12 and digits.isdigit() and digits[0] in "23456789" and _valid_verhoeff(digits)


def _valid_gstin(value: str) -> bool:
    normalized = value.upper()
    if not _GSTIN_RE.fullmatch(normalized):
        return False

    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total = 0
    factor = 1
    for character in reversed(normalized[:14]):
        product = alphabet.index(character) * factor
        total += (product // 36) + (product % 36)
        factor = 1 if factor == 2 else 2
    check_character = alphabet[(36 - (total % 36)) % 36]
    return normalized[-1] == check_character


class IndianPatternRecognizer(PatternRecognizer):
    """Pattern recognizer with a validation hook for Indian identifiers."""

    def __init__(self, entity_type: str, pattern: str, score: float = 0.85):
        super().__init__(
            supported_entity=entity_type,
            name=f"{entity_type}Recognizer",
            supported_language="en",
            patterns=[Pattern(name=f"{entity_type} pattern", regex=pattern, score=score)],
            global_regex_flags=re.IGNORECASE,
        )

    def validate_result(self, pattern_text: str) -> bool:
        entity_type = self.supported_entities[0]
        if entity_type == "IN_PAN":
            return _PAN_RE.fullmatch(pattern_text) is not None
        if entity_type == "IN_AADHAAR":
            return _valid_aadhaar(pattern_text)
        if entity_type == "IN_GSTIN":
            return _valid_gstin(pattern_text)
        return True


class IndianPhoneRecognizer(PatternRecognizer):
    """Recognize India mobile numbers, requiring context for bare 10-digit values."""

    # Bind the cue to this number, rather than any number in a nearby sentence.
    CONTEXT_RE = re.compile(
        r"\b(?:mobile(?:\s+phone)?|phone|call|contact|telephone|cell|whatsapp|"
        r"reach|message|text|dial|ring)(?:\s+(?:me|us|number|no\.?|on|at|is|to|via)){0,4}"
        r"\s*[:#=-]?\s*$", re.IGNORECASE,
    )
    NAMED_CONTACT_RE = re.compile(
        r"(?i:\b(?:contact|call|reach|message|text))\s+(?:[A-Z][a-z]+\s+){1,3}(?:at|on)\s*$"
    )
    FOLLOWING_RE = re.compile(
        r"^\s*(?:is\s+(?:my|our|the)\s+|\(\s*)(?:mobile|phone|whatsapp|cell)\b", re.I
    )
    ID_RE = re.compile(
        r"\b(?:order|invoice|reference|tracking|transaction|product|price|amount|total)"
        r"(?:\s+(?:id|number|no\.?))?(?:\s+is)?\s*[:#=-]?\s*$", re.I
    )

    def __init__(self):
        super().__init__(
            supported_entity="IN_PHONE_NUMBER",
            name="IndianPhoneRecognizer",
            supported_language="en",
            patterns=[Pattern(name="Indian mobile", regex=_INDIAN_PHONE_RE.pattern, score=0.85)],
            context=["mobile", "phone", "call", "contact", "telephone", "cell"],
        )

    def analyze(self, text: str, entities: list[str], nlp_artifacts: NlpArtifacts) -> list[RecognizerResult]:
        results = super().analyze(text, entities, nlp_artifacts)
        accepted = []
        for result in results:
            value = text[result.start : result.end]
            digits = re.sub(r"\D", "", value)
            before = text[max(0, result.start - 64):result.start]
            after = text[result.end:result.end + 40]
            if self.ID_RE.search(before) and not value.startswith("+"):
                continue
            if (len(digits) == 12 or self.CONTEXT_RE.search(before)
                    or self.NAMED_CONTACT_RE.search(before) or self.FOLLOWING_RE.search(after)):
                accepted.append(result)
        return accepted


class IndianBankAccountRecognizer(PatternRecognizer):
    """Context-gated, configurable recognizer for bank account number spans."""

    CONTEXT_RE = re.compile(
        r"\b(?:(?:bank\s+(?:account|acct\.?)|a\s*/\s*c\.?)(?:\s+(?:number|no\.?))?"
        r"|(?:account|acct\.?)\s+(?:number|no\.?))\s*(?:is\s*)?[:#-]?\s*$",
        re.IGNORECASE,
    )

    def __init__(self, min_digits: int = 9, max_digits: int = 18, context_window: int = 48):
        if min_digits < 1 or max_digits < min_digits or context_window < 0:
            raise ValueError("Invalid bank account recognizer configuration")
        self.min_digits = min_digits
        self.max_digits = max_digits
        self.context_window = context_window
        number_pattern = rf"(?<![0-9])[0-9](?:[ -]?[0-9]){{{min_digits - 1},{max_digits - 1}}}(?![0-9])"
        super().__init__(
            supported_entity="IN_BANK_ACCOUNT",
            name="IndianBankAccountRecognizer",
            supported_language="en",
            patterns=[Pattern(name="Contextual bank account", regex=number_pattern, score=0.6)],
            context=["bank account", "account number", "account no", "a/c"],
        )

    def analyze(self, text: str, entities: list[str], nlp_artifacts: NlpArtifacts) -> list[RecognizerResult]:
        results = super().analyze(text, entities, nlp_artifacts)
        accepted = []
        for result in results:
            value = text[result.start : result.end]
            digit_count = sum(character.isdigit() for character in value)
            if not self.min_digits <= digit_count <= self.max_digits:
                continue
            start = max(0, result.start - self.context_window)
            if self.CONTEXT_RE.search(text[start : result.start]):
                accepted.append(result)
        return accepted


def get_indian_recognizers() -> list[PatternRecognizer]:
    """Return the local India-focused recognizers to register with Presidio."""
    aadhaar_pattern = r"(?<![0-9])(?:[2-9][0-9]{11}|[2-9][0-9]{3} [0-9]{4} [0-9]{4}|[2-9][0-9]{3}-[0-9]{4}-[0-9]{4})(?![0-9])"
    gstin_pattern = r"(?<![A-Z0-9])[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z](?![A-Z0-9])"
    pan_pattern = r"(?<![A-Z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Z0-9])"
    return [
        IndianPatternRecognizer("IN_PAN", pan_pattern, score=0.85),
        IndianPatternRecognizer("IN_AADHAAR", aadhaar_pattern, score=0.95),
        IndianPatternRecognizer("IN_GSTIN", gstin_pattern, score=0.9),
        IndianPhoneRecognizer(),
        IndianBankAccountRecognizer(),
    ]
