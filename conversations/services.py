"""Atomic append-only storage after successful processing. No provider calls."""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound

from .models import Conversation, Message


def owned_conversation(user, conversation_id, *, lock=False):
    rows = Conversation.objects.filter(user=user, pk=conversation_id)
    if lock:
        rows = rows.select_for_update()
    conversation = rows.first()
    if conversation is None:
        raise NotFound()
    return conversation


@transaction.atomic
def save_successful_exchange(*, user, conversation_id, original, result, request_id):
    """Save a pair or nothing; never resurrect a conversation deleted in flight."""
    final = result.get("restored_response")
    if result.get("restoration_success") is not True or not isinstance(final, str) or not final.strip():
        raise ValueError("Only a successfully restored response can be saved.")
    if not isinstance(original, str) or not original.strip():
        raise ValueError("Approved message text is required.")
    conversation = (owned_conversation(user, conversation_id, lock=True) if conversation_id
                    else Conversation.objects.create(user=user))
    messages = Message.objects.bulk_create([
        Message(conversation=conversation, role=Message.Role.USER, content=original,
                processing_request_id=request_id),
        Message(conversation=conversation, role=Message.Role.ASSISTANT, content=final,
                processing_request_id=request_id),
    ])
    conversation.updated_at = timezone.now()
    conversation.save(update_fields=["updated_at"])
    return conversation, messages
