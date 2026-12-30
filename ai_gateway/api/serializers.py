"""Strict JSON input and public response contracts."""

from rest_framework import serializers

from ai_gateway.services.message_processing import MAX_MESSAGE_LENGTH, validate_message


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


class ProcessData(serializers.Serializer):
    response = serializers.CharField()
    entities_detected = serializers.IntegerField(min_value=0)
    entity_types = serializers.ListField(child=serializers.CharField())
    processing_time_ms = serializers.IntegerField(min_value=0)


class ProcessResult(serializers.Serializer):
    success = serializers.BooleanField()
    request_id = serializers.UUIDField()
    data = ProcessData()


class ErrorDetail(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()


class ErrorResult(serializers.Serializer):
    success = serializers.BooleanField()
    request_id = serializers.UUIDField()
    error = ErrorDetail()


class HealthResult(serializers.Serializer):
    status = serializers.CharField()
    service = serializers.CharField()
    version = serializers.CharField()
