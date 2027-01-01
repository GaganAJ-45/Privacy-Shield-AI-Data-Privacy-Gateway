"""Restore exact redactor tokens without scanning substituted values."""

import re
from collections.abc import Mapping

from redactor.services.redaction_service import ENTITY_PLACEHOLDERS

_FAMILIES = "|".join(sorted(set(ENTITY_PLACEHOLDERS.values())))
_TOKEN = re.compile(rf"\[(?:{_FAMILIES})_[1-9][0-9]*\]")
# A Markdown email link can wrap a valid token in a second pair of brackets.
# Accept only a matching label and destination, and restore it as plain text.
_EMAIL_LINK = re.compile(r"\[(?P<email>\[EMAIL_[1-9][0-9]*\])\]\(mailto:(?P=email)\)")
# Reserve placeholder-shaped expressions, including broken delimiters, while
# allowing ordinary bracketed prose such as [Your Name] and citations [1].
_CANDIDATE = re.compile(
    rf"\[+(?:{_FAMILIES})_[1-9][0-9]*\]+"
    rf"|\[\s*(?:(?:{_FAMILIES})(?=\s*(?:[^a-z\s]|$))|[a-z][a-z0-9_]*_[0-9])"
    rf"|(?<!\w)(?:{_FAMILIES})_(?:[a-z0-9_]*\]|[0-9]+\b)",
    re.IGNORECASE,
)


class RestorationError(ValueError):
    """A response or mapping cannot be restored safely."""


def restore_response(ai_response: str, placeholder_mapping: Mapping[str, str]) -> str:
    """Restore only tokens present in this request's mapping, in a single pass."""
    if not isinstance(ai_response, str) or not isinstance(placeholder_mapping, Mapping):
        raise TypeError("Expected response text and a placeholder mapping.")

    values = {}
    for token, value in placeholder_mapping.items():
        if not isinstance(token, str) or not _TOKEN.fullmatch(token):
            raise RestorationError("Invalid placeholder key.")
        if not isinstance(value, str) or not value.strip():
            raise RestorationError("Invalid placeholder value.")
        values[token] = value

    def replace(match: re.Match[str]) -> str:
        token = match.group()
        if token not in values:
            raise RestorationError("Unknown or malformed privacy placeholder.")
        return values[token]

    # Normalize syntax before substitution; original values are never rescanned.
    return _CANDIDATE.sub(replace, _EMAIL_LINK.sub(r"\g<email>", ai_response))
