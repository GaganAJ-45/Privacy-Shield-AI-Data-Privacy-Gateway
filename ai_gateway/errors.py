"""Translate failures to fixed public messages and metadata, never exception text."""

from django.http import JsonResponse

from privacy_shield.events import Code
from privacy_shield.exceptions import (
    DetectionError, DetectionOrRedactionError, EntityMatchingError,
    InternalServerError, MessageTooLong, MessageValidationError, RedactionError,
)
from restoration.services.restoration_service import RestorationError

from .services.gemini_service import (
    GeminiAuthenticationError, GeminiConfigurationError, GeminiPlaceholderError,
    GeminiRateLimitError, GeminiServiceError, GeminiUnavailableError,
)
from .services.message_processing import MAX_MESSAGE_LENGTH

BLOCKED = "Local privacy checks could not validate this message, so it was not sent."
# Specific subclasses must precede their base classes.
ERRORS = (
    (MessageTooLong, Code.INVALID_INPUT, "validation", 413,
     f"Messages must be {MAX_MESSAGE_LENGTH:,} characters or fewer."),
    (MessageValidationError, Code.INVALID_INPUT, "validation", 400,
     "Enter a message before processing."),
    (DetectionError, Code.DETECTION_FAILED, "detection", 500, BLOCKED),
    (EntityMatchingError, Code.ENTITY_MATCHING_FAILED, "matching", 500, BLOCKED),
    (RedactionError, Code.REDACTION_FAILED, "redaction", 500, BLOCKED),
    (DetectionOrRedactionError, Code.PRIVACY_CHECK_FAILED, "privacy", 500, BLOCKED),
    ((RestorationError, GeminiPlaceholderError), Code.RESTORATION_FAILED, "restoration", 502,
     "The response could not be restored safely."),
    (GeminiConfigurationError, Code.AI_PROVIDER_FAILED, "provider", 503,
     "Gemini is not configured. Check GEMINI_API_KEY."),
    (GeminiAuthenticationError, Code.AI_PROVIDER_FAILED, "provider", 503,
     "Gemini denied access. Check GEMINI_API_KEY and model permissions."),
    (GeminiRateLimitError, Code.AI_PROVIDER_FAILED, "provider", 429,
     "Gemini reached a rate or usage limit. Check your project quota."),
    (GeminiUnavailableError, Code.AI_PROVIDER_FAILED, "provider", 503,
     "Gemini is busy or timed out. Your local results are ready. Try again later."),
    (GeminiServiceError, Code.AI_PROVIDER_FAILED, "provider", 502,
     "Gemini could not complete this request. Please try again."),
    (InternalServerError, Code.INTERNAL_SERVER_ERROR, "internal", 500,
     "Processing could not be completed. Please try again."),
)


def describe_error(exc):
    rule = next((row for row in ERRORS if isinstance(exc, row[0])), ERRORS[-1])
    return rule[1:]


def error_response(exc):
    code, stage, status, message = describe_error(exc)
    payload = {"error": message}
    if code == Code.RESTORATION_FAILED:
        payload["restoration_success"] = False
    elif code == Code.AI_PROVIDER_FAILED and exc.local_result:
        for field in ("redacted_message", "detected_categories", "total_detected_entities"):
            if field in exc.local_result:
                payload[field] = exc.local_result[field]
    response = JsonResponse(payload, status=status)
    response._shield_code = code
    response._shield_stage = stage
    return response
