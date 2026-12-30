import os
from unittest.mock import Mock, patch

from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse
from tests import FormUserMixin

from ai_gateway.services.message_processing import (
    MAX_MESSAGE_LENGTH,
    DetectionOrRedactionError,
    MessageValidationError,
    process_message,
)
from ai_gateway.services.gemini_service import (
    GeminiAuthenticationError,
    GeminiConfigurationError,
    GeminiRateLimitError,
    GeminiServiceError,
    PLACEHOLDER_INSTRUCTIONS,
    generate_response,
)


@patch.dict(os.environ, {"GEMINI_API_KEY": "dummy", "GEMINI_MODEL": "gemini-3.8-flash"})
@patch("ai_gateway.services.gemini_service.genai.Client")
class GeminiServiceTests(FormUserMixin, SimpleTestCase):
    def test_dashboard_sends_only_validated_text(self, client):
        create = client.return_value.__enter__.return_value.interactions.create
        create.return_value = Mock(status="completed", output_text="  Reply to [EMAIL_1].  ")
        response = self.client.post("/process/", {"message": "Contact demo@example.com."})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["ai_response"], "Reply to [EMAIL_1].")
        payload = response.json()
        self.assertTrue(payload["restoration_success"])
        self.assertEqual(payload.pop("restored_response"), "  Reply to demo@example.com.  ")
        self.assertNotIn("demo@example.com", str(payload))
        self.assertNotIn("placeholder_mapping", payload)
        self.assertIn("no-store", response["Cache-Control"])
        create.assert_called_once_with(
            model="gemini-3.8-flash", input="Contact [EMAIL_1].",
            system_instruction=PLACEHOLDER_INSTRUCTIONS,
            generation_config={"max_output_tokens": 2048}, timeout=15.0, store=False,
        )

    @patch.dict(os.environ, {"GEMINI_FALLBACK_MODEL": "gemini-3.5-flash-lite"})
    def test_busy_primary_retries_only_sanitized_input(self, client):
        create = client.return_value.__enter__.return_value.interactions.create
        busy = RuntimeError("busy")
        busy.status_code = 503
        for failure in (busy, TimeoutError()):
            create.reset_mock()
            create.side_effect = [failure, Mock(status="completed", output_text="Done")]
            response = self.client.post("/process/", {"message": "Contact demo@example.com."})
            self.assertEqual(response.status_code, 200)
            self.assertEqual([c.kwargs["model"] for c in create.call_args_list],
                             ["gemini-3.8-flash", "gemini-3.5-flash-lite"])
            for call in create.call_args_list:
                self.assertEqual(call.kwargs["input"], "Contact [EMAIL_1].")
                self.assertFalse(call.kwargs["store"])

    @patch.dict(os.environ, {"GEMINI_API_KEY": ""})
    def test_missing_key_keeps_only_local_preview(self, client):
        response = self.client.post("/process/", {"message": "Contact demo@example.com."})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["redacted_message"], "Contact [EMAIL_1].")
        self.assertEqual(response.json()["total_detected_entities"], 1)
        self.assertNotIn("placeholder_mapping", response.json())
        self.assertNotIn("demo@example.com", response.content.decode())
        client.assert_not_called()

    def test_bad_reply_never_retries_or_exposes_partial_restoration(self, client):
        create = client.return_value.__enter__.return_value.interactions.create
        for token in ("[EMAIL_2]", "[EMAIL_bad]"):
            create.reset_mock()
            create.return_value = Mock(status="completed", output_text=f"[EMAIL_1] and {token}")
            response = self.client.post("/process/", {"message": "Contact demo@example.com."})
            self.assertEqual(response.status_code, 502)
            self.assertFalse(response.json()["restoration_success"])
            self.assertEqual(set(response.json()), {"restoration_success", "error"})
            self.assertNotIn("demo@example.com", response.content.decode())
            create.assert_called_once()

    def test_sdk_failure_is_safe(self, client):
        create = client.return_value.__enter__.return_value.interactions.create
        create.side_effect = RuntimeError("private details")
        with self.assertRaises(GeminiServiceError) as raised:
            generate_response("Sanitized text")
        self.assertNotIn("private details", str(raised.exception))

    def test_empty_input_is_rejected(self, client):
        with self.assertRaises(ValueError):
            generate_response("  ")
        client.assert_not_called()

    def test_placeholder_validation(self, client):
        create = client.return_value.__enter__.return_value.interactions.create
        create.return_value = Mock(status="completed", output_text="Hello [PERSON_1]")
        self.assertEqual(generate_response("[PERSON_1] [PAN_1]"), "Hello [PERSON_1]")
        with self.assertRaises(GeminiServiceError):
            generate_response("[PERSON_2]")

    def test_quota_error(self, client):
        error = RuntimeError("quota")
        error.status_code = 429
        client.return_value.__enter__.return_value.interactions.create.side_effect = error
        with self.assertRaises(GeminiRateLimitError):
            generate_response("Sanitized request")


class MessageProcessingTests(SimpleTestCase):
    def setUp(self):
        self.original = "Contact synthetic.user@example.test about the request."
        self.detected_value = "synthetic.user@example.test"
        self.sanitized = "Contact [EMAIL_1] about the request."
        self.detections = [{
            "entity_type": "EMAIL_ADDRESS",
            "value": self.detected_value,
            "start": self.original.index(self.detected_value),
            "end": self.original.index(self.detected_value) + len(self.detected_value),
            "score": 0.95,
        }]
        self.mapping = {"[EMAIL_1]": self.detected_value}

    def test_empty_and_oversized_messages_are_rejected(self):
        with self.assertRaises(MessageValidationError):
            process_message("  ", detector=Mock(), redactor=Mock(), ai_generator=Mock())
        with self.assertRaises(MessageValidationError):
            process_message("x" * (MAX_MESSAGE_LENGTH + 1), detector=Mock(), redactor=Mock(), ai_generator=Mock())

    def test_detection_and_redaction_precede_ai_and_only_sanitized_text_is_sent(self):
        events = []
        detector = Mock(side_effect=lambda message: events.append("detect") or (
            self.detections if message == self.original else []
        ))
        redactor = Mock(side_effect=lambda message, detections: events.append("redact") or {
            "redacted_message": self.sanitized,
            "placeholder_mapping": self.mapping,
            "redaction_success": True,
            "redaction_metadata": {"entity_counts": {"EMAIL_ADDRESS": 1}},
        })
        ai_generator = Mock(side_effect=lambda text: events.append("ai") or "Here is a reply.")

        result = process_message(
            self.original,
            detector=detector,
            redactor=redactor,
            ai_generator=ai_generator,
        )

        self.assertEqual(events, ["detect", "redact", "detect", "ai"])
        self.assertEqual(detector.call_count, 2)
        ai_generator.assert_called_once_with(self.sanitized)
        sent_text = ai_generator.call_args.args[0]
        self.assertNotIn(self.detected_value, sent_text)
        self.assertNotIn(str(self.mapping), repr(ai_generator.call_args))
        self.assertNotIn("placeholder_mapping", result)
        self.assertEqual(result["detected_categories"], [{"entity_type": "EMAIL_ADDRESS", "count": 1}])
        self.assertEqual(result["total_detected_entities"], 1)

    def test_ai_is_not_called_when_redaction_raises_or_fails(self):
        ai_generator = Mock()
        with self.assertRaises(DetectionOrRedactionError):
            process_message(
                self.original,
                detector=Mock(return_value=self.detections),
                redactor=Mock(side_effect=RuntimeError("synthetic redaction failure")),
                ai_generator=ai_generator,
            )
        ai_generator.assert_not_called()

        with self.assertRaises(DetectionOrRedactionError):
            process_message(
                self.original,
                detector=Mock(return_value=self.detections),
                redactor=Mock(return_value={"redaction_success": False, "redacted_message": None}),
                ai_generator=ai_generator,
            )
        ai_generator.assert_not_called()

    def test_ai_is_not_called_if_a_detected_value_remains(self):
        ai_generator = Mock()
        with self.assertRaises(DetectionOrRedactionError):
            process_message(
                self.original,
                detector=Mock(return_value=self.detections),
                redactor=Mock(return_value={
                    "redaction_success": True,
                    "redacted_message": self.original,
                    "placeholder_mapping": self.mapping,
                }),
                ai_generator=ai_generator,
            )
        ai_generator.assert_not_called()

    def test_detector_failure_blocks_ai(self):
        ai_generator = Mock()
        with self.assertRaises(DetectionOrRedactionError):
            process_message(
                self.original,
                detector=Mock(side_effect=RuntimeError("sensitive detector detail")),
                redactor=Mock(),
                ai_generator=ai_generator,
            )
        ai_generator.assert_not_called()

    @patch("ai_gateway.services.message_processing.generate_response", return_value="A mocked local test reply.")
    def test_existing_local_detector_and_redactor_run_before_gemini_gateway(self, generate):
        original = "Please contact synthetic.person@example.com about this request."

        result = process_message(original)

        self.assertNotIn("synthetic.person@example.com", result["redacted_message"])
        self.assertIn("[EMAIL_", result["redacted_message"])
        generate.assert_called_once_with(result["redacted_message"])
        self.assertEqual(result["detected_categories"], [{"entity_type": "EMAIL_ADDRESS", "count": 1}])

    def test_four_supplied_synthetic_workflows_with_mocked_gemini(self):
        cases = (
            (
                "My name is Arjun Kumar. My email is arjun.test@example.com. My phone number is +91 9876543210. My PAN is ABCDE1234F. Please help me draft a professional email.",
                "My name is [PERSON_1]. My email is [EMAIL_1]. My phone number is [PHONE_1]. My PAN is [PAN_1]. Please help me draft a professional email.",
            ),
            (
                "My order ID is 456789. The product price is Rs. 25000. Quantity: 5. Please prepare an order summary.",
                "My order ID is 456789. The product price is Rs. 25000. Quantity: 5. Please prepare an order summary.",
            ),
            (
                "Arjun Kumar requested a report. Please send the report to Arjun. Mr. Arjun Kumar will review it.",
                "[PERSON_1] requested a report. Please send the report to [PERSON_1]. Mr. [PERSON_1] will review it.",
            ),
            (
                "Explain the difference between Python and Django in simple terms.",
                "Explain the difference between Python and Django in simple terms.",
            ),
        )

        for message, expected_sanitized in cases:
            with self.subTest(case=message[:28]):
                sent = []
                result = process_message(
                    message,
                    ai_generator=lambda sanitized: sent.append(sanitized) or "Mock reply",
                )
                self.assertEqual(result["redacted_message"], expected_sanitized)
                self.assertEqual(sent, [expected_sanitized])
                self.assertNotIn("placeholder_mapping", result)


class MessageProcessingViewTests(FormUserMixin, TestCase):
    def test_health_endpoint_remains_available(self):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_empty_and_oversized_requests_are_rejected_before_processing(self):
        with patch("ai_gateway.views.process_message") as process:
            empty = self.client.post(reverse("process-message"), {"message": " "})
            large = self.client.post(reverse("process-message"), {"message": "a" * (MAX_MESSAGE_LENGTH + 1)})

        self.assertEqual(empty.status_code, 400)
        self.assertEqual(large.status_code, 413)
        process.assert_not_called()

    @patch("ai_gateway.views.process_message")
    def test_success_response_contains_redacted_text_counts_and_ai_reply(self, process):
        process.return_value = {
            "redacted_message": "Contact [EMAIL_1]",
            "ai_response": "A generated reply.",
            "detected_categories": [{"entity_type": "EMAIL_ADDRESS", "count": 1}],
            "total_detected_entities": 1,
        }
        response = self.client.post(reverse("process-message"), {"message": "message supplied by user"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["redacted_message"], "Contact [EMAIL_1]")
        self.assertNotIn("placeholder_mapping", response.json())
        self.assertIn("no-store", response["Cache-Control"])

    @patch("ai_gateway.services.message_processing.generate_response", return_value="Reply using [EMAIL_1].")
    def test_post_endpoint_runs_local_detection_redaction_and_mocked_ai(self, generate):
        message = "Please contact synthetic.person@example.com about the request."
        response = self.client.post(reverse("process-message"), {"message": message})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["redacted_message"], "Please contact [EMAIL_1] about the request.")
        self.assertEqual(payload["detected_categories"], [{"entity_type": "EMAIL_ADDRESS", "count": 1}])
        self.assertNotIn("synthetic.person@example.com", payload["redacted_message"])
        generate.assert_called_once_with(payload["redacted_message"])

    @patch("ai_gateway.views.process_message", side_effect=GeminiRateLimitError("provider detail"))
    def test_rate_limit_produces_a_readable_safe_error(self, process):
        response = self.client.post(reverse("process-message"), {"message": "synthetic request"})

        self.assertEqual(response.status_code, 429)
        self.assertIn("rate or usage limit", response.json()["error"])
        self.assertNotIn("provider detail", response.content.decode())

    @patch("ai_gateway.views.process_message", side_effect=GeminiAuthenticationError("private auth detail"))
    def test_provider_authentication_failure_is_safe(self, process):
        response = self.client.post(reverse("process-message"), {"message": "synthetic request"})

        self.assertEqual(response.status_code, 503)
        self.assertIn("Check GEMINI_API_KEY", response.json()["error"])
        self.assertNotIn("private auth detail", response.content.decode())

    @patch("ai_gateway.views.process_message", side_effect=GeminiConfigurationError("no key"))
    def test_missing_key_gets_safe_configuration_message(self, process):
        response = self.client.post(reverse("process-message"), {"message": "valid request"})

        self.assertEqual(response.status_code, 503)
        self.assertIn("GEMINI_API_KEY", response.json()["error"])
        self.assertNotIn("no key", response.content.decode())

    @patch("ai_gateway.views.process_message", side_effect=RuntimeError("synthetic private error"))
    def test_unexpected_errors_do_not_return_exception_details(self, process):
        response = self.client.post(reverse("process-message"), {"message": "private input"})

        self.assertEqual(response.status_code, 500)
        self.assertNotIn("synthetic private error", response.content.decode())
        self.assertNotIn("private input", response.content.decode())

    def test_csrf_is_required_for_dashboard_submission(self):
        csrf_client = Client(enforce_csrf_checks=True)
        page = csrf_client.get(reverse("dashboard"))
        self.assertEqual(page.status_code, 200)
        url = reverse("process-message")
        blocked = csrf_client.post(url, {"message": "valid message"})
        self.assertEqual(blocked.status_code, 403)

        csrf_token = csrf_client.cookies["csrftoken"].value
        with patch("ai_gateway.views.process_message", return_value={
            "redacted_message": "Safe text",
            "ai_response": "Reply",
            "detected_categories": [],
            "total_detected_entities": 0,
        }) as process:
            accepted = csrf_client.post(
                url,
                {"message": "valid message"},
                HTTP_X_CSRFTOKEN=csrf_token,
            )
        self.assertEqual(accepted.status_code, 200)
        process.assert_called_once()


