"""Return only approved messages, including for parser and authentication errors."""

from django.conf import settings
from django.http import JsonResponse
from rest_framework.exceptions import APIException, NotAuthenticated, PermissionDenied, Throttled, ValidationError

from ai_gateway.errors import describe_error
from privacy_shield.events import Code
from privacy_shield.processing_trace import public_stages


HTTP_ERRORS = {
    400: "Provide a JSON object with a non-empty message string.",
    401: "Authentication is required.",
    403: "Access denied.",
    404: "API endpoint not found.",
    405: "Method not allowed.",
    406: "Request an application/json response.",
    413: "Request too large.",
    415: "Use Content-Type: application/json.",
}

REGISTRATION_MESSAGES = {
    Code.INVALID_INPUT: "Check the required fields, names and email address.",
    Code.REGISTRATION_FAILED: "Unable to create an account with these details.",
    Code.WEAK_PASSWORD: "Choose a stronger password that meets the password policy.",
    Code.PASSWORD_MISMATCH: "The passwords do not match.",
    Code.INVALID_PHONE_NUMBER: "Enter a valid phone number.",
    Code.TERMS_NOT_ACCEPTED: "Accept the terms to create an account.",
    Code.RATE_LIMITED: "Too many registration attempts. Please try again later.",
}


def registration_error(request, exc):
    code = Code.INVALID_INPUT
    if isinstance(exc, Throttled):
        code = Code.RATE_LIMITED
    elif isinstance(exc, ValidationError):
        # Use only known codes, never serializer details or submitted field names.
        codes = exc.get_codes()
        if isinstance(codes, dict):
            codes = next(iter(codes.values()), [])
        if codes:
            code = next((item for item in REGISTRATION_MESSAGES if item == codes[0]), code)
    response = api_error(request, exc.status_code, code=code, stage="registration",
                         message=REGISTRATION_MESSAGES[code])
    if isinstance(exc, Throttled) and exc.wait:
        response["Retry-After"] = str(exc.wait)
    return response


def api_error(request, status, *, code=None, stage="validation", message=None, pipeline_stages=None):
    if code is None:
        if status in (401, 403):
            code = Code.ACCESS_DENIED
        elif status >= 500:
            code, stage = Code.INTERNAL_SERVER_ERROR, "internal"
        else:
            code = Code.INVALID_INPUT
    payload = {
        "success": False,
        "request_id": str(request.request_id),
        "error": {"code": code.value, "message": message or HTTP_ERRORS.get(
            status, "Processing could not be completed."
        )},
    }
    observed = public_stages(pipeline_stages)
    if observed is not None:
        payload["pipeline_stages"] = observed
    response = JsonResponse(payload, status=status)
    response._shield_code = code
    response._shield_stage = stage
    return response


def handle_exception(exc, context):
    request = context["request"]
    if isinstance(exc, APIException):
        name = request.resolver_match.view_name
        if isinstance(exc, NotAuthenticated):
            stale = bool(request.COOKIES.get(settings.SESSION_COOKIE_NAME))
            response = api_error(
                request, 401, stage="session",
                code=Code.SESSION_EXPIRED if stale else Code.AUTHENTICATION_REQUIRED,
                message="Session expired. Sign in again." if stale else "Authentication required.",
            )
            if getattr(exc, "auth_header", None):
                response["WWW-Authenticate"] = exc.auth_header
            return response
        if isinstance(exc, PermissionDenied) and str(exc.detail).startswith("CSRF Failed:"):
            return api_error(request, 403, code=Code.CSRF_FAILED, stage="session",
                             message="CSRF check failed. Refresh the token and try again.")
        if name == "api:login" and isinstance(exc, Throttled):
            response = api_error(request, 429, stage="login", code=Code.RATE_LIMIT_EXCEEDED,
                                 message="Too many login attempts. Please try again later.")
            response["Retry-After"] = str(exc.wait)
            return response
        if name == "api:login" and exc.status_code == 400:
            return api_error(request, 400, stage="login", message="Provide a valid email and password.")
        if name == "api:register" and exc.status_code in (400, 429):
            return registration_error(request, exc)
        response = api_error(request, exc.status_code)
        if exc.status_code == 401 and getattr(exc, "auth_header", None):
            response["WWW-Authenticate"] = exc.auth_header
        return response

    code, stage, status, message = describe_error(exc)
    if code == Code.AI_PROVIDER_FAILED:
        message = "AI processing is unavailable. Please try again later."
    return api_error(request, status, code=code, stage=stage, message=message,
                     pipeline_stages=getattr(exc, "pipeline_stages", None)
                     if request.resolver_match.view_name == "api:process" else None)
