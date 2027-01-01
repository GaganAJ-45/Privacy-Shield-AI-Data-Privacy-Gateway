"""Thin HTTP adapters. Only process_message can dispatch a message to Gemini."""

from time import perf_counter_ns
from django.db import DatabaseError

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_gateway.services.message_processing import process_message
from privacy_shield.processing_trace import STAGE_IDS, public_stages
from privacy_shield.events import Code, emit
from conversations.services import owned_conversation, save_successful_exchange
from conversations.serializers import ConversationData
from reports.services.analytics import capture_processing
from .serializers import ErrorResult, HealthResult, ProcessRequest, ProcessResult


EXAMPLE_ID = "6b6f71a5-73ea-45a7-8263-f6e401328a9e"
ERROR_STATUSES = {
    400: "Malformed JSON or invalid message",
    401: "Missing or invalid Django credentials",
    403: "Non-local caller or invalid session CSRF token",
    404: "Owned saved conversation not found",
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
            "Successful responses include comparison stages from this execution. "
            "Detection spans use zero-based half-open Unicode code-point offsets. "
            "Responses are no-store; failures exclude intermediate stages. "
            "Both successes and observed pipeline failures include allowlisted pipeline_stages. "
            "Redaction starts before and encloses entity matching; its duration includes matching. "
            "Unknown denotes unconfirmed completion, including interrupted enclosing work. "
            "History is off by default. JSON save_conversation=true explicitly approves storing "
            "only this user message and a successful final restored reply. Optional conversation_id "
            "must belong to the authenticated user. No comparison or pipeline artifacts are stored. "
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
            OpenApiExample("Explicitly save a successful exchange", request_only=True,
                           value={"message": "Explain rain.", "save_conversation": True}),
            OpenApiExample("Restored reply", response_only=True, value={
                "success": True, "request_id": EXAMPLE_ID,
                "pipeline_stages": [{"stage": stage, "outcome": "completed"} for stage in STAGE_IDS],
                "data": {"response": "Please contact demo@example.com.",
                         "entities_detected": 1, "entity_types": ["EMAIL_ADDRESS"],
                         "redacted_message": "Contact [EMAIL_1].",
                         "ai_response": "Please contact [EMAIL_1].",
                         "detection_spans": [{"start": 8, "end": 24, "entity_type": "EMAIL_ADDRESS"}],
                         "offset_convention": "unicode_code_points_half_open",
                         "entities_masked": 1, "processing_outcome": "completed",
                         "provider_submission_attempted": True,
                         "processing_time_ms": 1250},
            }),
            OpenApiExample("Invalid request", response_only=True, status_codes=["400"], value={
                "success": False, "request_id": EXAMPLE_ID,
                "error": {"code": "INVALID_INPUT", "message": "Enter a message before processing."},
            }),
            OpenApiExample("Provider failure with observed stages", response_only=True, status_codes=["502"], value={
                "success": False, "request_id": EXAMPLE_ID,
                "error": {"code": "AI_PROVIDER_FAILED", "message": "AI processing is unavailable. Please try again later."},
                "pipeline_stages": [{"stage": stage, "outcome":
                    "failed" if stage == "ai_generation" else
                    "not_reached" if stage == "restoration" else "completed"}
                    for stage in STAGE_IDS],
            }),
        ],
    )
    def post(self, request):
        start = perf_counter_ns()
        incoming = ProcessRequest(data=request.data)
        incoming.is_valid(raise_exception=True)
        should_save = incoming.validated_data["save_conversation"]
        destination = incoming.validated_data.get("conversation_id")
        if should_save and destination:
            # Ownership must be established before any provider invocation.
            owned_conversation(request.user, destination)
        with capture_processing(request):
            result = process_message(incoming.validated_data["message"])
        history = None
        if should_save:
            try:
                conversation, messages = save_successful_exchange(
                    user=request.user, conversation_id=destination,
                    original=incoming.validated_data["message"], result=result,
                    request_id=request.request_id)
                history = {"saved": True, "conversation": ConversationData(conversation).data,
                           "user_message_id": str(messages[0].pk), "assistant_message_id": str(messages[1].pk)}
            except DatabaseError:
                # Atomic rollback prevents partial records. Do not replay a paid
                # provider request just because storage failed after generation.
                emit("error", "internal", code=Code.INTERNAL_SERVER_ERROR)
                history = {"saved": False, "error_code": "HISTORY_SAVE_FAILED"}
        payload = {
            "success": True,
            "request_id": str(request.request_id),
            "pipeline_stages": public_stages(result.get("pipeline_stages")),
            "data": {
                "response": result["restored_response"],
                "redacted_message": result.get("redacted_message"),
                "ai_response": result.get("generated_response", result.get("ai_response")),
                "detection_spans": result.get("detection_spans"),
                "offset_convention": "unicode_code_points_half_open",
                "entities_masked": result.get("entities_masked"),
                "processing_outcome": result.get("processing_outcome"),
                "provider_submission_attempted": result.get("provider_submission_attempted"),
                "entities_detected": result["total_detected_entities"],
                "entity_types": [item["entity_type"] for item in result["detected_categories"]],
                "processing_time_ms": (perf_counter_ns() - start) // 1_000_000,
            },
        }
        if history is not None:
            payload["data"]["history"] = history
        return Response(payload, headers={"Cache-Control": "no-store"})


class HealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(description="Application liveness only. No database or AI probe.",
                   responses={200: HealthResult, 405: ErrorResult, 406: ErrorResult})
    def get(self, request):
        return Response({"status": "healthy", "service": "Privacy Shield", "version": "1.0"})
