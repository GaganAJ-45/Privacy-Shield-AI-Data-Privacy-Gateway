"""Fail-closed local detection and redaction workflow before AI processing."""

from __future__ import annotations

from collections import Counter
from typing import Any, Callable, Mapping, Sequence

from pii_detector.services.detection_service import detect_pii
from redactor.services.redaction_service import redact_message
from restoration.services.restoration_service import RestorationError, restore_response

from ai_gateway.services.gemini_service import GeminiServiceError, generate_response

MAX_MESSAGE_LENGTH = 2000


class MessageValidationError(ValueError):
    """Raised for missing, blank, or oversized messages."""


class DetectionOrRedactionError(RuntimeError):
    """Raised when local privacy processing cannot be trusted to have succeeded."""


def process_message(
    message: str,
    *,
    detector: Callable[[str], Sequence[Mapping[str, Any]]] | None = None,
    redactor: Callable[..., Mapping[str, Any]] | None = None,
    ai_generator: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """Detect and redact locally, validate the result, then call the AI gateway.

    Only the validated ``redacted_message`` is passed to ``ai_generator``.
    Detection records and the redactor's placeholder mapping remain in memory
    in this function and are not returned to the browser or persisted.
    """
    if not isinstance(message, str) or not message.strip():
        raise MessageValidationError("Enter a message before processing.")
    if len(message) > MAX_MESSAGE_LENGTH:
        raise MessageValidationError(
            f"Messages must be {MAX_MESSAGE_LENGTH:,} characters or fewer."
        )

    local_detector = detector or detect_pii
    local_redactor = redactor or redact_message
    send_to_ai = ai_generator or generate_response

    try:
        detections = local_detector(message)
        if not isinstance(detections, Sequence) or isinstance(detections, (str, bytes)):
            raise DetectionOrRedactionError("Detection returned an invalid result.")
        redaction = local_redactor(message, detections)
    except DetectionOrRedactionError:
        raise
    except Exception:
        # Never return detector/redactor exceptions because they may include input data.
        raise DetectionOrRedactionError("Local privacy processing failed.") from None

    if not isinstance(redaction, Mapping) or redaction.get("redaction_success") is not True:
        raise DetectionOrRedactionError("Redaction did not validate.")
    sanitized_text = redaction.get("redacted_message")
    if not isinstance(sanitized_text, str):
        raise DetectionOrRedactionError("Redaction did not return sanitized text.")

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

    try:
        reply = send_to_ai(sanitized_text)
        if not isinstance(reply, str) or not reply.strip():
            raise GeminiServiceError("Empty AI response.")
    except GeminiServiceError as exc:
        # Only the validated preview and aggregate counts can leave this function.
        exc.local_result = local_result
        raise

    try:
        restored = restore_response(reply, redaction.get("placeholder_mapping"))
    except (TypeError, RestorationError):
        raise RestorationError("Response restoration failed.") from None
    return {
        **local_result,
        "ai_response": reply.strip(),
        "restored_response": restored,
        "restoration_success": True,
    }
