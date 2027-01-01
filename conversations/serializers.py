from rest_framework import serializers

from .models import Conversation, Message


class ConversationData(serializers.ModelSerializer):
    class Meta:
        model = Conversation
        fields = ["id", "title", "created_at", "updated_at"]
        read_only_fields = fields


class MessageData(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ["id", "role", "content", "created_at", "processing_request_id"]
        read_only_fields = fields


class ConversationInput(serializers.Serializer):
    title = serializers.CharField(max_length=120, trim_whitespace=True)

    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - {"title"}:
            raise serializers.ValidationError({"non_field_errors": ["Provide only a title."]})
        if "title" in data and not isinstance(data["title"], str):
            raise serializers.ValidationError({"title": ["Title must be text."]})
        return super().to_internal_value(data)


class ConversationPage(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = ConversationData(many=True)


class MessagePage(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = MessageData(many=True)


class ConversationResult(serializers.Serializer):
    success = serializers.BooleanField()
    request_id = serializers.UUIDField()
    data = ConversationData()


class ConversationListResult(ConversationResult):
    data = ConversationPage()


class MessageListResult(ConversationResult):
    data = MessagePage()
