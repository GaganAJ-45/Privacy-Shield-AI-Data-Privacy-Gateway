"""Thin HTTP adapters. Only process_message can dispatch a message to Gemini."""

from time import perf_counter_ns

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_gateway.services.message_processing import process_message
from .serializers import ErrorResult, HealthResult, ProcessRequest, ProcessResult


EXAMPLE_ID = "6b6f71a5-73ea-45a7-8263-f6e401328a9e"
ERROR_STATUSES = {
    400: "Malformed JSON or invalid message",
    401: "Missing or invalid Django credentials",
    403: "Non-local caller or invalid session CSRF token",
    405: "Unsupported method",
    406: "Unsupported Accept header",
    413: "Message exceeds the character limit",
    415: "Unsupported media type",
    429: "Provider quota reached",
    500: "Local privacy checks failed or internal error",
    502: "Provider response or local restoration failed",
    503: "Provider unavailable",
}


class ProcessView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description=(
            "Local authenticated clients only. Submit application/json. The privacy pipeline "
            "redacts locally before AI processing and restores the reply locally. "
            "Use your session cookie and the updated X-CSRFToken after login. "
            "Local Basic authentication is also supported. Use synthetic data for experiments."
        ),
        request=ProcessRequest,
        responses={
            200: ProcessResult,
            **{status: OpenApiResponse(ErrorResult, description=description)
               for status, description in ERROR_STATUSES.items()},
        },
        examples=[
            OpenApiExample("Synthetic request", request_only=True,
                           value={"message": "Contact demo@example.com."}),
            OpenApiExample("Restored reply", response_only=True, value={
                "success": True, "request_id": EXAMPLE_ID,
                "data": {"response": "Please contact demo@example.com.",
                         "entities_detected": 1, "entity_types": ["EMAIL_ADDRESS"],
                         "processing_time_ms": 1250},
            }),
            OpenApiExample("Invalid request", response_only=True, status_codes=["400"], value={
                "success": False, "request_id": EXAMPLE_ID,
                "error": {"code": "INVALID_INPUT", "message": "Enter a message before processing."},
            }),
        ],
    )
    def post(self, request):
        start = perf_counter_ns()
        incoming = ProcessRequest(data=request.data)
        incoming.is_valid(raise_exception=True)
        result = process_message(incoming.validated_data["message"])
        return Response({
            "success": True,
            "request_id": str(request.request_id),
            "data": {
                "response": result["restored_response"],
                "entities_detected": result["total_detected_entities"],
                "entity_types": [item["entity_type"] for item in result["detected_categories"]],
                "processing_time_ms": (perf_counter_ns() - start) // 1_000_000,
            },
        })


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(description="Application liveness only. No database or AI probe.",
                   responses={200: HealthResult, 405: ErrorResult, 406: ErrorResult})
    def get(self, request):
        return Response({"status": "healthy", "service": "Privacy Shield", "version": "1.0"})
