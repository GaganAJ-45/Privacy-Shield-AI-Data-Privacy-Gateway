"""Correlate each request, including middleware rejections, without logging URLs."""

from time import perf_counter_ns
from uuid import uuid4

from .events import Code, emit, request_id


class RequestTrackingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = uuid4()
        token = request_id.set(request.request_id)
        start = perf_counter_ns()
        try:
            response = self.get_response(request)
            if request.path == "/api/v1/process/":
                response["Cache-Control"] = "no-store"
            response["X-Request-ID"] = str(request.request_id)
            status = response.status_code
            code = getattr(response, "_shield_code", None)
            stage = getattr(response, "_shield_stage", "request")
            if code is None:
                if status >= 500:
                    code = Code.INTERNAL_SERVER_ERROR
                elif status in (401, 403):
                    code = Code.ACCESS_DENIED
                elif status in (400, 405, 413):
                    code = Code.INVALID_INPUT
            if code:
                response["X-Error-Code"] = code.value
                if status >= 500 or code == Code.AI_PROVIDER_FAILED:
                    emit("error", stage, code=code, status=status)
                if code not in (Code.AI_PROVIDER_FAILED, Code.INTERNAL_SERVER_ERROR):
                    emit("security", stage, code=code, status=status)
            emit("application", "request", status=status, code=code,
                 duration_ms=(perf_counter_ns() - start) // 1_000_000)
            return response
        finally:
            request_id.reset(token)
