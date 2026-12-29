"""HTTP endpoints for the local-redaction-first AI gateway."""

from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST
from restoration.services.restoration_service import RestorationError

from ai_gateway.services.message_processing import (
    MAX_MESSAGE_LENGTH,
    DetectionOrRedactionError,
    MessageValidationError,
    process_message,
)
from ai_gateway.services.gemini_service import (
    GeminiAuthenticationError,
    GeminiConfigurationError,
    GeminiPlaceholderError,
    GeminiRateLimitError,
    GeminiServiceError,
    GeminiUnavailableError,
)


@sensitive_post_parameters("message")
@never_cache
@require_POST
def process_message_view(request):
    """Validate and process a user message without persisting its contents."""
    message = request.POST.get("message")
    if not isinstance(message, str) or not message.strip():
        return JsonResponse({"error": "Enter a message before processing."}, status=400)
    if len(message) > MAX_MESSAGE_LENGTH:
        return JsonResponse(
            {"error": f"Messages must be {MAX_MESSAGE_LENGTH:,} characters or fewer."},
            status=413,
        )

    try:
        result = process_message(message)
    except MessageValidationError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except (RestorationError, GeminiPlaceholderError):
        return JsonResponse(
            {"error": "The response could not be restored safely.", "restoration_success": False},
            status=502,
        )
    except GeminiServiceError as exc:
        status, error = 502, "Gemini could not complete this request. Please try again."
        if isinstance(exc, GeminiConfigurationError):
            status, error = 503, "Gemini is not configured. Add GEMINI_API_KEY to .env."
        elif isinstance(exc, GeminiAuthenticationError):
            status, error = 503, "Gemini denied access. Check GEMINI_API_KEY and model permissions."
        elif isinstance(exc, GeminiRateLimitError):
            status, error = 429, "Gemini reached a rate or usage limit. Check your project quota."
        elif isinstance(exc, GeminiUnavailableError):
            status, error = 503, "Gemini is busy or timed out. Your local results are ready. Try again later."
        return JsonResponse({**(exc.local_result or {}), "error": error}, status=status)
    except DetectionOrRedactionError:
        return JsonResponse(
            {"error": "Local privacy checks could not validate this message, so it was not sent."},
            status=500,
        )
    except Exception:
        # Do not expose exception details or POST content in DEBUG error pages.
        return JsonResponse(
            {"error": "Processing could not be completed. Please try again."},
            status=500,
        )

    return JsonResponse(result)
