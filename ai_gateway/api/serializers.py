"""Strict JSON input and public response contracts."""

from rest_framework import serializers

from ai_gateway.services.message_processing import MAX_MESSAGE_LENGTH, validate_message
from privacy_shield.processing_trace import STAGE_IDS
from conversations.serializers import ConversationData


class PipelineStage(serializers.Serializer):
    stage = serializers.ChoiceField(choices=STAGE_IDS)
    outcome = serializers.ChoiceField(choices=["completed", "failed", "not_reached", "unknown"])
    duration_ms = serializers.IntegerField(min_value=0, required=False)


class MessageField(serializers.CharField):
    def to_internal_value(self, data):
        # DRF's ordinary CharField also accepts numbers. Check the raw value first.
        if not isinstance(data, str):
            raise serializers.ValidationError("Expected a string.")
        validate_message(data)
        return super().to_internal_value(data)


class ProcessRequest(serializers.Serializer):
    message = MessageField(max_length=MAX_MESSAGE_LENGTH, trim_whitespace=False,
                           help_text="Non-blank JSON string. Whitespace counts toward the limit.")
    save_conversation = serializers.BooleanField(default=False,
        help_text="Explicit consent to store this submitted message and successful final reply only. Default false.")
    conversation_id = serializers.UUIDField(required=False, allow_null=True,
        help_text="Owned destination; omitted creates a conversation only after successful processing.")

    def validate(self, attrs):
        if "save_conversation" in self.initial_data and type(self.initial_data["save_conversation"]) is not bool:
            raise serializers.ValidationError("Saving consent must be a JSON boolean.")
        if attrs.get("conversation_id") and not attrs["save_conversation"]:
            raise serializers.ValidationError("Explicit saving consent is required.")
        return attrs


class HistorySaveResult(serializers.Serializer):
    saved = serializers.BooleanField()
    conversation = ConversationData(required=False)
    user_message_id = serializers.UUIDField(required=False)
    assistant_message_id = serializers.UUIDField(required=False)
    error_code = serializers.ChoiceField(choices=["HISTORY_SAVE_FAILED"], required=False)


class DetectionSpan(serializers.Serializer):
    start = serializers.IntegerField(min_value=0)
    end = serializers.IntegerField(min_value=1)
    entity_type = serializers.CharField()


class ProcessData(serializers.Serializer):
    response = serializers.CharField()
    entities_detected = serializers.IntegerField(min_value=0)
    entity_types = serializers.ListField(child=serializers.CharField())
    processing_time_ms = serializers.IntegerField(min_value=0)
    redacted_message = serializers.CharField()
    ai_response = serializers.CharField(help_text="Generated text before local restoration.")
    detection_spans = DetectionSpan(many=True)
    offset_convention = serializers.ChoiceField(choices=["unicode_code_points_half_open"])
    entities_masked = serializers.IntegerField(min_value=0, allow_null=True)
    processing_outcome = serializers.ChoiceField(choices=["completed"])
    provider_submission_attempted = serializers.BooleanField()
    history = HistorySaveResult(required=False, help_text="Only included when saving was explicitly requested.")


class ProcessResult(serializers.Serializer):
    success = serializers.BooleanField()
    request_id = serializers.UUIDField()
    data = ProcessData()
    pipeline_stages = PipelineStage(many=True, required=False, allow_null=True,
                                    help_text="Observed execution order. Redaction encloses entity matching; its duration includes matching.")


class ErrorDetail(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()


class ErrorResult(serializers.Serializer):
    success = serializers.BooleanField()
    request_id = serializers.UUIDField()
    error = ErrorDetail()
    pipeline_stages = PipelineStage(many=True, required=False,
                                    help_text="Present only when pipeline execution was observed. No result text is included.")


class HealthResult(serializers.Serializer):
    status = serializers.CharField()
    service = serializers.CharField()
    version = serializers.CharField()
