"""Owned, paginated history. Message writes are restricted to the processing API."""
from drf_spectacular.utils import OpenApiParameter, extend_schema
from django.db import transaction
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Conversation
from .serializers import (ConversationData, ConversationInput, ConversationResult,
                          ConversationListResult, MessageData, MessageListResult)
from .services import owned_conversation


def envelope(request, data, status=200):
    return Response({"success": True, "request_id": str(request.request_id), "data": data},
                    status=status, headers={"Cache-Control": "no-store"})


class HistoryPage(PageNumberPagination):
    page_size = 20

    def data(self, request, rows, serializer):
        page = self.paginate_queryset(rows, request)
        return {"count": self.page.paginator.count, "next": self.get_next_link(),
                "previous": self.get_previous_link(), "results": serializer(page, many=True).data}


class ConversationListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="conversations_list", responses=ConversationListResult, parameters=[OpenApiParameter("page", int)],
                   description="Only your saved conversations, newest activity first. Page size 20.")
    def get(self, request):
        rows = Conversation.objects.filter(user=request.user)
        return envelope(request, HistoryPage().data(request, rows, ConversationData))

    @extend_schema(operation_id="conversations_create", request=ConversationInput, responses={201: ConversationResult},
                   description="Explicitly create an empty saved conversation. Title only; never auto-derived from message text.")
    def post(self, request):
        incoming = ConversationInput(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        conversation = Conversation.objects.create(user=request.user, **incoming.validated_data)
        return envelope(request, ConversationData(conversation).data, status=201)


class ConversationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="conversations_retrieve", responses=ConversationResult)
    def get(self, request, conversation_id):
        return envelope(request, ConversationData(owned_conversation(request.user, conversation_id)).data)

    @extend_schema(operation_id="conversations_rename", request=ConversationInput, responses=ConversationResult)
    def patch(self, request, conversation_id):
        conversation = owned_conversation(request.user, conversation_id)
        incoming = ConversationInput(data=request.data)
        incoming.is_valid(raise_exception=True)
        conversation.title = incoming.validated_data["title"]
        conversation.save(update_fields=["title", "updated_at"])
        return envelope(request, ConversationData(conversation).data)

    @extend_schema(operation_id="conversations_delete", responses={204: None}, description="Permanently delete your conversation and all its stored messages.")
    def delete(self, request, conversation_id):
        with transaction.atomic():
            owned_conversation(request.user, conversation_id, lock=True).delete()
        return Response(status=204, headers={"Cache-Control": "no-store"})


class ConversationMessagesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="conversation_messages_list", responses=MessageListResult, parameters=[OpenApiParameter("page", int)],
                   description="Approved user text and final replies only, newest first. Page size 40; no comparison artifacts or diagnostics.")
    def get(self, request, conversation_id):
        conversation = owned_conversation(request.user, conversation_id)
        pagination = HistoryPage()
        pagination.page_size = 40
        return envelope(request, pagination.data(request, conversation.messages.all(), MessageData))
