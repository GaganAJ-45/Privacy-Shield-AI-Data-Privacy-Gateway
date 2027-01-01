"""HTTP endpoints for the local-redaction-first AI gateway."""

from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST
from privacy_shield.events import Code
from reports.services.analytics import capture_processing

from .errors import error_response
from .services.message_processing import process_message, validate_message


@sensitive_post_parameters("message")
@never_cache
@require_POST
def process_message_view(request):
    """Preserve the authenticated legacy form-encoded JSON endpoint."""
    if not request.user.is_authenticated:
        response = JsonResponse({"error": "Sign in before processing a message."}, status=401)
        response._shield_code = Code.AUTHENTICATION_REQUIRED
        response._shield_stage = "session"
        return response
    message = request.POST.get("message")
    try:
        validate_message(message)
        with capture_processing(request):
            result = process_message(message)
        # Preserve the legacy JSON contract; comparison fields are opt-in
        # through the authenticated versioned REST endpoint only.
        return JsonResponse({key: value for key, value in result.items() if key in {
            "redacted_message", "detected_categories", "total_detected_entities",
            "ai_response", "restored_response", "restoration_success",
        }})
    except Exception as exc:
        return error_response(exc)
