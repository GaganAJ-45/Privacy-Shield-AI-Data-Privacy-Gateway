"""Synthetic, isolated MySQL tests. The Gemini client is always disconnected."""
import logging
import os
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import DatabaseError, IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from privacy_shield.events import MetadataFormatter
from .models import Conversation, Message
from .services import save_successful_exchange

BASE = "/api/v1/conversations/"
PROCESS = "/api/v1/process/"
PRIVATE = "demo@example.com"


class ConversationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="history-one@example.com", password="Synthetic-Password-735!")
        cls.other = get_user_model().objects.create_user(username="history-two@example.com", password="Synthetic-Password-842!")

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(self.user)
        self.enterContext(patch.dict(os.environ, {"GEMINI_API_KEY": "offline-test-credential", "GEMINI_MODEL": "test", "GEMINI_FALLBACK_MODEL": ""}))
        self.sdk = self.enterContext(patch("ai_gateway.services.gemini_service.genai.Client"))
        self.create = self.sdk.return_value.__enter__.return_value.interactions.create
        self.create.return_value = SimpleNamespace(status="completed", output_text="Please contact [EMAIL_1].")

    def process(self, **extra):
        return self.api.post(PROCESS, {"message": f"Contact {PRIVATE}.", **extra}, format="json")

    def saved(self):
        response = self.process(save_conversation=True)
        self.assertEqual(response.status_code, 200)
        history = response.json()["data"]["history"]
        self.assertTrue(history["saved"])
        return history

    def test_default_is_temporary_and_preserves_old_contract(self):
        response = self.process()
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("history", response.json()["data"])
        self.assertFalse(Conversation.objects.exists())
        self.assertFalse(Message.objects.exists())

    def test_explicit_consent_stores_only_approved_pair(self):
        history = self.saved()
        conversation = Conversation.objects.get(pk=history["conversation"]["id"])
        self.assertEqual(conversation.user, self.user)
        self.assertEqual(conversation.title, "New conversation")
        messages = list(conversation.messages.order_by("created_at"))
        self.assertEqual([(m.role, m.content) for m in messages], [("user", f"Contact {PRIVATE}."), ("assistant", f"Please contact {PRIVATE}.")])
        self.assertEqual(messages[0].processing_request_id, messages[1].processing_request_id)
        self.assertEqual(str(messages[0].pk), history["user_message_id"])
        self.assertEqual(self.create.call_count, 1)
        call = self.create.call_args.kwargs
        self.assertEqual(call["input"], "Contact [EMAIL_1].")
        self.assertNotIn(PRIVATE, str(call))
        self.assertNotIn("placeholder_mapping", str(call))
        self.assertNotIn(PRIVATE, str(conversation))
        self.assertNotIn(PRIVATE, str(messages[0]))
        self.assertEqual({f.name for f in Message._meta.fields}, {"id", "conversation", "role", "content", "created_at", "processing_request_id"})

    def test_consent_requires_actual_boolean_and_owned_destination(self):
        for value in ("true", "false", 1, [], None):
            self.assertEqual(self.process(save_conversation=value).status_code, 400)
        self.assertEqual(self.process(conversation_id=str(uuid4())).status_code, 400)
        self.sdk.assert_not_called()
        self.assertFalse(Message.objects.exists())

    def test_append_existing_only_with_fresh_consent(self):
        first = self.saved()
        conversation_id = first["conversation"]["id"]
        self.process()
        self.assertEqual(Message.objects.count(), 2)
        self.assertEqual(self.process(save_conversation=True, conversation_id=conversation_id).status_code, 200)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(Message.objects.count(), 4)

    def test_all_endpoints_require_authentication(self):
        client = APIClient()
        conversation = Conversation.objects.create(user=self.user)
        for method, path, body in (("get", BASE, None), ("post", BASE, {}), ("get", f"{BASE}{conversation.pk}/", None), ("patch", f"{BASE}{conversation.pk}/", {"title": "Other"}), ("delete", f"{BASE}{conversation.pk}/", None), ("get", f"{BASE}{conversation.pk}/messages/", None)):
            response = getattr(client, method)(path, body, format="json")
            self.assertEqual(response.status_code, 401)

    def test_create_retrieve_and_rename(self):
        created = self.api.post(BASE, {"title": "Synthetic discussion"}, format="json")
        self.assertEqual(created.status_code, 201)
        data = created.json()["data"]
        self.assertEqual(set(data), {"id", "title", "created_at", "updated_at"})
        self.assertEqual(Conversation.objects.get(pk=data["id"]).user, self.user)
        path = f"{BASE}{data['id']}/"
        self.assertEqual(self.api.get(path).json()["data"], data)
        renamed = self.api.patch(path, {"title": "会話 about rain"}, format="json")
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.json()["data"]["title"], "会話 about rain")
        self.assertIn("no-store", renamed["Cache-Control"])

    def test_invalid_titles_and_unexpected_privilege_fields(self):
        for data in ({"title": "  "}, {"title": "x" * 121}, {"title": 123}, {"title": "A", "user": self.other.pk}, {"messages": []}, []):
            self.assertEqual(self.api.post(BASE, data, format="json").status_code, 400)
        self.assertFalse(Conversation.objects.exists())

    def test_owner_isolation_for_read_rename_delete_and_processing(self):
        conversation = Conversation.objects.create(user=self.other, title="Other private title")
        Message.objects.create(conversation=conversation, role="user", content="Other synthetic private content")
        self.assertEqual(self.api.get(BASE).json()["data"]["count"], 0)
        for method, path in (("get", f"{BASE}{conversation.pk}/"), ("patch", f"{BASE}{conversation.pk}/"), ("delete", f"{BASE}{conversation.pk}/"), ("get", f"{BASE}{conversation.pk}/messages/")):
            response = getattr(self.api, method)(path, {"title": "Changed"}, format="json")
            self.assertEqual(response.status_code, 404)
            self.assertNotIn("Other", str(response.json()))
        self.assertEqual(self.process(save_conversation=True, conversation_id=str(conversation.pk)).status_code, 404)
        self.sdk.assert_not_called()
        self.assertTrue(Message.objects.filter(conversation=conversation).exists())

    def test_delete_cascades_only_owned_messages(self):
        history = self.saved()
        other = Conversation.objects.create(user=self.other)
        response = self.api.delete(f"{BASE}{history['conversation']['id']}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Message.objects.exists())
        self.assertTrue(Conversation.objects.filter(pk=other.pk).exists())

    def test_conversation_pagination_and_recent_activity(self):
        Conversation.objects.bulk_create([Conversation(user=self.user) for _ in range(45)])
        self.assertEqual(len(self.api.get(BASE).json()["data"]["results"]), 20)
        self.assertEqual(len(self.api.get(BASE, {"page": 3}).json()["data"]["results"]), 5)
        self.assertEqual(self.api.get(BASE, {"page": 99}).status_code, 404)
        oldest = Conversation.objects.filter(user=self.user).order_by("created_at").first()
        self.process(save_conversation=True, conversation_id=str(oldest.pk))
        self.assertEqual(self.api.get(BASE).json()["data"]["results"][0]["id"], str(oldest.pk))

    def test_message_pagination_and_refresh_persistence(self):
        history = self.saved()
        conversation = Conversation.objects.get(pk=history["conversation"]["id"])
        for _ in range(20):
            save_successful_exchange(user=self.user, conversation_id=conversation.pk, original="Explain rain.", result={"restoration_success": True, "restored_response": "Rain comes from clouds."}, request_id=uuid4())
        client = APIClient()
        client.force_login(self.user)
        page = client.get(f"{BASE}{conversation.pk}/messages/").json()["data"]
        self.assertEqual(page["count"], 42)
        self.assertEqual(len(page["results"]), 40)
        self.assertEqual(len(client.get(f"{BASE}{conversation.pk}/messages/", {"page": 2}).json()["data"]["results"]), 2)
        for row in page["results"]:
            self.assertEqual(set(row), {"id", "role", "content", "created_at", "processing_request_id"})
        self.assertEqual(client.get(BASE).json()["data"]["count"], 1)

    def test_failed_pipeline_does_not_create_history(self):
        for target in ("detect_pii", "redact_message", "restore_response"):
            self.create.reset_mock()
            with patch("ai_gateway.services.message_processing." + target, side_effect=RuntimeError(PRIVATE)):
                response = self.process(save_conversation=True)
            self.assertGreaterEqual(response.status_code, 500)
            self.assertFalse(Message.objects.exists())
            self.assertFalse(Conversation.objects.exists())
            if target != "restore_response":
                self.create.assert_not_called()
        self.create.side_effect = RuntimeError(PRIVATE)
        self.assertEqual(self.process(save_conversation=True).status_code, 502)
        self.assertFalse(Message.objects.exists())

    def test_storage_failure_rolls_back_pair_without_replaying_provider(self):
        with patch("conversations.services.Message.objects.bulk_create", side_effect=DatabaseError(PRIVATE)):
            response = self.process(save_conversation=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["history"], {"saved": False, "error_code": "HISTORY_SAVE_FAILED"})
        self.assertFalse(Conversation.objects.exists())
        self.assertFalse(Message.objects.exists())
        self.assertEqual(self.create.call_count, 1)

    def test_secondary_privacy_and_matching_failures_never_save(self):
        from pii_detector.services.detection_service import detect_pii
        detections = detect_pii(f"Contact {PRIVATE}.")
        with patch("ai_gateway.services.message_processing.detect_pii", side_effect=[detections, detections]):
            self.assertEqual(self.process(save_conversation=True).status_code, 500)
        with patch("redactor.services.redaction_service.match_person_entities", side_effect=RuntimeError(PRIVATE)):
            self.assertEqual(self.process(save_conversation=True).status_code, 500)
        self.sdk.assert_not_called()
        self.assertFalse(Message.objects.exists())
        self.assertFalse(Conversation.objects.exists())

    def test_deleted_destination_is_not_resurrected_after_generation(self):
        conversation = Conversation.objects.create(user=self.user)
        def reply(**kwargs):
            conversation.delete()
            return SimpleNamespace(status="completed", output_text="Please contact [EMAIL_1].")
        self.create.side_effect = reply
        response = self.process(save_conversation=True, conversation_id=str(conversation.pk))
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Conversation.objects.exists())
        self.assertFalse(Message.objects.exists())

    def test_database_constraints_and_incomplete_response_rejection(self):
        conversation = Conversation.objects.create(user=self.user)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Message.objects.create(conversation=conversation, role="system", content="Synthetic")
        with self.assertRaises(ValueError):
            save_successful_exchange(user=self.user, conversation_id=conversation.pk, original="Synthetic", result={"restored_response": "Incomplete"}, request_id=uuid4())
        self.assertFalse(Message.objects.exists())

    def test_session_csrf_is_preserved(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(BASE, {}, format="json").status_code, 403)
        token = client.get("/api/v1/auth/csrf/").json()["csrf_token"]
        created = client.post(BASE, {}, format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(created.status_code, 201)
        path = f"{BASE}{created.json()['data']['id']}/"
        self.assertEqual(client.patch(path, {"title": "Renamed"}, format="json").status_code, 403)
        self.assertEqual(client.delete(path).status_code, 403)

    def test_contents_and_credentials_are_not_logged(self):
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(MetadataFormatter())
        for channel in ("application", "error", "security"):
            logger = logging.getLogger("shield." + channel)
            logger.addHandler(handler)
            self.addCleanup(logger.removeHandler, handler)
        history = self.saved()
        self.api.get(f"{BASE}{history['conversation']['id']}/messages/")
        self.api.patch(f"{BASE}{history['conversation']['id']}/", {"title": "Private synthetic title"}, format="json")
        for value in (PRIVATE, "Please contact", "Private synthetic title", "offline-test-credential", "[EMAIL_1]"):
            self.assertNotIn(value, stream.getvalue())
