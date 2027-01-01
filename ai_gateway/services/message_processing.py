"""Fail-closed local detection and redaction workflow before AI processing."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Callable, Mapping, Sequence

from pii_detector.services.detection_service import detect_pii
from privacy_shield.events import emit
from reports.services.analytics import observe_detections
from privacy_shield.processing_trace import processing_stage, trace_pipeline
from privacy_shield.exceptions import (
    DetectionError, DetectionOrRedactionError, EntityMatchingError,
    MessageTooLong, MessageValidationError, RedactionError,
)
from redactor.services.redaction_service import ENTITY_PLACEHOLDERS, redact_message
from restoration.services.restoration_service import RestorationError, restore_response

from ai_gateway.services.gemini_service import GeminiServiceError, generate_response

MAX_MESSAGE_LENGTH = 2000


def validate_message(message):
    if not isinstance(message, str) or not message.strip():
        raise MessageValidationError("Enter a message before processing.")
    if len(message) > MAX_MESSAGE_LENGTH:
        raise MessageTooLong(f"Messages must be {MAX_MESSAGE_LENGTH:,} characters or fewer.")


def _validate_mapping(message, detections, sanitized, mapping):
    """Bind each new token to its first source span, including shared aliases."""
    if not isinstance(mapping, Mapping):
        raise DetectionOrRedactionError("Invalid redaction mapping.")
    expected = {}
    cursor = offset = 0
    seen = set()
    for item in sorted(detections, key=lambda row: row["start"]):
        start, end = item["start"], item["end"]
        if (start, end) in seen:  # Exact duplicate phone recognizers.
            continue
        seen.add((start, end))
        offset += start - cursor
        family = ENTITY_PLACEHOLDERS[item["entity_type"]]
        match = re.match(rf"\[{family}_[1-9][0-9]*\]", sanitized[offset:])
        if not match or match.group() in message:
            raise DetectionOrRedactionError("Invalid replacement token.")
        expected.setdefault(match.group(), message[start:end])
        offset += len(match.group())
        cursor = end
    if expected != mapping:
        raise DetectionOrRedactionError("Inconsistent redaction mapping.")


@trace_pipeline
def process_message(
    message: str,
    *,
    detector: Callable[[str], Sequence[Mapping[str, Any]]] | None = None,
    redactor: Callable[..., Mapping[str, Any]] | None = None,
    ai_generator: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """Detect and redact locally, validate the result, then call the AI gateway.

    Only the validated ``redacted_message`` is passed to ``ai_generator``.
    Only allowlisted span metadata is public. Values and placeholder mappings
    remain request-local and are never serialized.
    """
    validate_message(message)

    local_detector = detector or detect_pii
    local_redactor = redactor or redact_message
    send_to_ai = ai_generator or generate_response

    try:
        with processing_stage("detection"):
            detections = local_detector(message)
            if not isinstance(detections, Sequence) or isinstance(detections, (str, bytes)):
                raise DetectionError()
    except Exception:
        raise DetectionError() from None
    observe_detections(detections)
    with processing_stage("redaction"):
        try:
            redaction = local_redactor(message, detections)
        except EntityMatchingError:
            raise
        except Exception:
            raise RedactionError() from None

        if not isinstance(redaction, Mapping) or redaction.get("redaction_success") is not True:
            raise RedactionError("Redaction did not validate.")
        sanitized_text = redaction.get("redacted_message")
        if not isinstance(sanitized_text, str):
            raise RedactionError("Redaction did not return sanitized text.")

    with processing_stage("privacy_validation"):
        # Re-scan the resulting text locally. Any remaining supported entity or an
        # inability to complete this validation blocks the provider request.
        try:
            remaining_detections = local_detector(sanitized_text)
        except Exception:
            raise DetectionOrRedactionError("The redacted message could not be verified locally.") from None
        if not isinstance(remaining_detections, Sequence) or isinstance(remaining_detections, (str, bytes)):
            raise DetectionOrRedactionError("The redacted message verification returned an invalid result.")
        if remaining_detections:
            raise DetectionOrRedactionError("Supported PII remained after redaction.")

        # Defense in depth: every supplied detected value must have disappeared.
        # This check may block a message conservatively if a value appears elsewhere.
        try:
            for item in detections:
                value = item.get("value") if isinstance(item, Mapping) else None
                if isinstance(value, str) and value and value in sanitized_text:
                    raise DetectionOrRedactionError("A detected value remained after redaction.")
        except DetectionOrRedactionError:
            raise
        except Exception:
            raise DetectionOrRedactionError("Redaction output could not be validated.") from None

        mapping = redaction.get("placeholder_mapping")
        _validate_mapping(message, detections, sanitized_text, mapping)
        counts = Counter(
            item.get("entity_type")
            for item in detections
            if isinstance(item, Mapping) and isinstance(item.get("entity_type"), str)
        )
        local_result = {
            "redacted_message": sanitized_text,
            "detected_categories": [
                {"entity_type": entity_type, "count": count}
                for entity_type, count in sorted(counts.items())
            ],
            "total_detected_entities": sum(counts.values()),
        }

    emit("application", "privacy", entity_count=local_result["total_detected_entities"])
    with processing_stage("ai_generation"):
        try:
            reply = send_to_ai(sanitized_text)
            if not isinstance(reply, str) or not reply.strip():
                raise GeminiServiceError("Empty AI response.")
        except GeminiServiceError as exc:
            # Only the validated preview and aggregate counts can leave this function.
            exc.local_result = local_result
            raise

    with processing_stage("restoration"):
        try:
            restored = restore_response(reply, mapping)
        except Exception:
            raise RestorationError("Response restoration failed.") from None
    return {
        **local_result,
        "ai_response": reply.strip(),
        "generated_response": reply,
        "restored_response": restored,
        "restoration_success": True,
        "detection_spans": [
            {"start": item["start"], "end": item["end"], "entity_type": item["entity_type"]}
            for item in detections
        ],
        "entities_masked": redaction.get("redaction_count"),
        "processing_outcome": "completed",
        "provider_submission_attempted": True,
    }
