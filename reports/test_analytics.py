"""Synthetic data only; Gemini is mocked throughout."""
import os
import logging
from io import StringIO
from datetime import datetime, timedelta, timezone as dt_timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import DatabaseError, IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from conversations.models import Conversation
from privacy_shield.exceptions import DetectionError, EntityMatchingError, RedactionError, DetectionOrRedactionError
from restoration.services.restoration_service import RestorationError
from .models import ProcessingRecord
from .services.analytics import capture_processing, observe_detections, record_once
from privacy_shield.events import MetadataFormatter

SUMMARY = "/api/v1/analytics/summary/"
PROCESS = "/api/v1/process/"


class AnalyticsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="analytics-one")
        cls.other = get_user_model().objects.create_user(username="analytics-two")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.enterContext(patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-key", "GEMINI_MODEL": "test", "GEMINI_FALLBACK_MODEL": ""}))
        sdk = self.enterContext(patch("ai_gateway.services.gemini_service.genai.Client"))
        self.provider = sdk.return_value.__enter__.return_value.interactions.create
        self.provider.return_value = SimpleNamespace(status="completed", output_text="Contact [EMAIL_1].")

    def process(self, **extra):
        return self.client.post(PROCESS, {"message": "Contact demo@example.com.", **extra}, format="json")

    def row(self, **changes):
        defaults = dict(user=self.user, request_id=uuid4(), timestamp=timezone.now(),
                        outcome="successful", entity_counts={"EMAIL_ADDRESS": 2}, duration_ms=100)
        return ProcessingRecord.objects.create(**(defaults | changes))

    def test_authentication_and_owner_isolation(self):
        self.row()
        self.row(user=self.other, entity_counts={"PERSON": 999})
        self.assertEqual(APIClient().get(SUMMARY).status_code, 401)
        result = self.client.get(SUMMARY)
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result["Cache-Control"])
        self.assertEqual(result.json()["data"]["total_requests"], 1)
        self.assertNotIn("PERSON", result.json()["data"]["entity_counts"])

    def test_aggregation_and_unavailable(self):
        self.row()
        self.row(outcome="privacy-blocked", entity_counts=None, duration_ms=200)
        self.row(outcome="failed", entity_counts={"PERSON": 1}, duration_ms=300)
        data = self.client.get(SUMMARY).json()["data"]
        self.assertEqual([data[key] for key in ("total_requests", "successful", "privacy_blocked", "failed", "total_detected", "detection_unavailable")], [3, 1, 1, 1, 3, 1])
        self.assertEqual(data["average_duration_ms"], 200)
        self.assertEqual(sum(day["requests"] for day in data["requests_over_time"]), 3)

    def test_empty_summary_and_invalid_filter(self):
        data = self.client.get(SUMMARY).json()["data"]
        self.assertEqual(data["total_requests"], 0)
        self.assertIsNone(data["average_duration_ms"])
        self.assertEqual(len(data["requests_over_time"]), 7)
        self.assertEqual(self.client.get(SUMMARY, {"period": "forever"}).status_code, 400)

    @override_settings(TIME_ZONE="UTC")
    def test_calendar_boundaries_all_filters(self):
        now = datetime(2026, 5, 12, 12, tzinfo=dt_timezone.utc)
        midnight = now.replace(hour=0)
        for period, days in (("today", 1), ("7d", 7), ("30d", 30)):
            with self.subTest(period=period):
                ProcessingRecord.objects.all().delete()
                start = midnight - timedelta(days=days - 1)
                for stamp in (start - timedelta(microseconds=1), start, now, now + timedelta(microseconds=1)):
                    self.row(timestamp=stamp)
                with patch("reports.api.timezone.now", return_value=now):
                    data = self.client.get(SUMMARY, {"period": period}).json()["data"]
                self.assertEqual(data["total_requests"], 2)
                self.assertEqual(len(data["requests_over_time"]), days)

    @override_settings(TIME_ZONE="Asia/Kolkata")
    def test_local_day_boundary(self):
        now = datetime(2026, 5, 12, 1, tzinfo=dt_timezone.utc)
        self.row(timestamp=datetime(2026, 5, 11, 18, 30, tzinfo=dt_timezone.utc))
        self.row(timestamp=datetime(2026, 5, 11, 18, 29, tzinfo=dt_timezone.utc))
        with patch("reports.api.timezone.now", return_value=now):
            data = self.client.get(SUMMARY, {"period": "today"}).json()["data"]
        self.assertEqual(data["total_requests"], 1)

    def test_database_uniqueness_and_idempotent_recording(self):
        row = self.row()
        record_once(user=self.user, request_id=row.pk, timestamp=timezone.now(),
                    outcome="failed", entity_counts={}, duration_ms=999)
        self.assertEqual(ProcessingRecord.objects.count(), 1)
        row.refresh_from_db()
        self.assertEqual(row.outcome, "successful")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.row(request_id=row.pk)

    def test_success_history_off_actual_pipeline_and_metadata_only(self):
        response = self.process()
        self.assertEqual(response.status_code, 200)
        row = ProcessingRecord.objects.get()
        self.assertEqual(str(row.pk), response.json()["request_id"])
        self.assertEqual(row.outcome, "successful")
        self.assertEqual(row.entity_counts, {"EMAIL_ADDRESS": 1})
        self.assertGreaterEqual(row.duration_ms, 0)
        self.assertFalse(Conversation.objects.exists())
        self.assertEqual(self.provider.call_args.kwargs["input"], "Contact [EMAIL_1].")
        self.assertNotIn("demo@example.com", str(self.provider.call_args))
        self.assertEqual({f.name for f in ProcessingRecord._meta.fields},
            {"request_id", "user", "timestamp", "outcome", "entity_counts", "duration_ms"})
        self.assertNotIn("demo@example.com", str(ProcessingRecord.objects.values().get()))

    def test_history_on_is_independent(self):
        self.assertEqual(self.process(save_conversation=True).status_code, 200)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(ProcessingRecord.objects.count(), 1)
        Conversation.objects.all().delete()
        self.assertEqual(ProcessingRecord.objects.count(), 1)

    def test_rejected_inputs_do_not_count(self):
        self.client.post(PROCESS, {"message": ""}, format="json")
        APIClient().post(PROCESS, {"message": "Hello"}, format="json")
        self.assertFalse(ProcessingRecord.objects.exists())
        self.provider.assert_not_called()

    def test_privacy_failures_block_provider_and_count_once(self):
        cases = [
            ("detect_pii", DetectionError()),
            ("redact_message", EntityMatchingError()),
            ("redact_message", RedactionError()),
            ("_validate_mapping", DetectionOrRedactionError()),
        ]
        for name, error in cases:
            with self.subTest(name=name, error=type(error).__name__):
                ProcessingRecord.objects.all().delete()
                with patch("ai_gateway.services.message_processing." + name, side_effect=error):
                    response = self.process()
                self.assertGreaterEqual(response.status_code, 400)
                row = ProcessingRecord.objects.get()
                self.assertEqual(row.outcome, "privacy-blocked")
                self.assertEqual(row.entity_counts, None if name == "detect_pii" else {"EMAIL_ADDRESS": 1})
        self.provider.assert_not_called()

    def test_provider_and_restoration_failures(self):
        for name, error in (("generate_response", RuntimeError("synthetic secret")),
                            ("restore_response", RestorationError("synthetic secret"))):
            with self.subTest(name=name):
                ProcessingRecord.objects.all().delete()
                with patch("ai_gateway.services.message_processing." + name, side_effect=error):
                    response = self.process()
                self.assertGreaterEqual(response.status_code, 400)
                self.assertNotIn("synthetic secret", str(response.content))
                self.assertEqual(ProcessingRecord.objects.get().outcome, "failed")
                self.assertEqual(ProcessingRecord.objects.get().entity_counts, {"EMAIL_ADDRESS": 1})
        self.assertEqual(self.provider.call_count, 1)

    def test_write_failure_does_not_discard_success_or_bypass_checks(self):
        output = StringIO()
        handler = logging.StreamHandler(output)
        handler.setFormatter(MetadataFormatter())
        logger = logging.getLogger("shield.error")
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        with patch("reports.models.ProcessingRecord.objects.get_or_create", side_effect=DatabaseError("sensitive SQL")):
            response = self.process()
            self.assertEqual(response.status_code, 200)
            with patch("ai_gateway.services.message_processing.detect_pii", side_effect=RuntimeError()):
                self.assertGreaterEqual(self.process().status_code, 400)
        self.assertEqual(self.provider.call_count, 1)
        self.assertFalse(ProcessingRecord.objects.exists())
        self.assertIn("INTERNAL_SERVER_ERROR", output.getvalue())
        for secret in ("sensitive SQL", "demo@example.com", "synthetic-test-key", "placeholder_mapping"):
            self.assertNotIn(secret, output.getvalue())

    def test_request_context_isolation_and_allowlist(self):
        first = SimpleNamespace(user=self.user, request_id=uuid4())
        second = SimpleNamespace(user=self.other, request_id=uuid4())
        with capture_processing(first):
            observe_detections([{"entity_type": "PERSON", "value": "Private"}])
            with capture_processing(second):
                observe_detections([{"entity_type": "SECRET_VALUE", "value": "Private"}])
        self.assertEqual(ProcessingRecord.objects.get(pk=first.request_id).entity_counts, {"PERSON": 1})
        self.assertIsNone(ProcessingRecord.objects.get(pk=second.request_id).entity_counts)

    def test_legacy_endpoint_is_recorded(self):
        self.client.force_login(self.user)
        response = self.client.post("/process/", {"message": "Contact demo@example.com."})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ProcessingRecord.objects.get().outcome, "successful")
