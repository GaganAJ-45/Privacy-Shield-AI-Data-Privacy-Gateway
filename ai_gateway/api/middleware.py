"""Keep local development endpoints private and normalize Django-level errors."""

from django.conf import settings
from django.http import JsonResponse
from django.utils.cache import add_never_cache_headers

from .errors import api_error


class ApiBoundaryMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def process_view(self, request, view_func, view_args, view_kwargs):
        name = request.resolver_match.view_name
        if name != "process-message" and (not name.startswith("api:") or name == "api:health"):
            return None
        if not settings.LOCAL_ONLY:
            return None
        # Never trust a forwarded address as proof of a local caller.
        if request.META.get("REMOTE_ADDR") in ("127.0.0.1", "::1") and not any(
            key in request.META for key in ("HTTP_FORWARDED", "HTTP_X_FORWARDED_FOR", "HTTP_X_REAL_IP")
        ):
            return None
        if name == "process-message":
            response = JsonResponse({"error": "Access denied."}, status=403)
            add_never_cache_headers(response)
            return response
        return api_error(request, 403)

    def __call__(self, request):
        response = self.get_response(request)
        if request.path_info.startswith("/api/"):
            if response.status_code >= 400 and not hasattr(response, "_shield_code"):
                response = api_error(request, response.status_code)
            add_never_cache_headers(response)
        return response
