"""Public contract and privacy checks with a disconnected provider."""

import base64
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import Client, TestCase
from rest_framework.test import APIClient

from privacy_shield.events import MetadataFormatter
from . import PipelineCase, answer

PROCESS = "/api/v1/process/"
HEALTH = "/api/v1/health/"
PRIVATE = "demo@example.com"
SERVICE = "ai_gateway.services.message_processing."


def authenticated():
    client = APIClient()
    client.force_authenticate(user=SimpleNamespace(is_authenticated=True))
    return client


class ApiTests(PipelineCase):
    def setUp(self):
        super().setUp()
        self.api = authenticated()

    def send(self, message):
        return self.api.post(PROCESS, {"message": message}, format="json")

    def envelope(self, response, status=200, code=None):
        self.assertEqual(response.status_code, status)
        self.assertIn("no-store", response["Cache-Control"])
        payload = response.json()
        self.assertEqual(UUID(response["X-Request-ID"]).version, 4)
        self.assertEqual(payload["request_id"], response["X-Request-ID"])
        self.assertIs(payload["success"], code is None)
        expected = {"success", "request_id", "error" if code else "data"}
        if "pipeline_stages" in payload:
            expected.add("pipeline_stages")
        self.assertEqual(set(payload), expected)
        if code:
            self.assertEqual(response["X-Error-Code"], code)
            self.assertEqual(set(payload["error"]), {"code", "message"})
            self.assertEqual(payload["error"]["code"], code)
            self.assertTrue(payload["error"]["message"])
            for marker in (PRIVATE, "offline-test-credential", "[EMAIL_1]", "Traceback"):
                self.assertFalse(marker in str(payload))
        else:
            data = payload["data"]
            self.assertEqual(set(data), {"response", "entities_detected", "entity_types",
                                        "processing_time_ms", "redacted_message", "ai_response",
                                        "detection_spans", "offset_convention", "entities_masked",
                                        "processing_outcome", "provider_submission_attempted"})
            self.assertGreaterEqual(data["processing_time_ms"], 0)
            return data

    def test_multiple_types_and_minimal_reply(self):
        self.create.side_effect = [answer("Hello [PERSON_1].")]
        result = self.envelope(self.send("My name is Ravi Kumar. My email is demo@example.com."))
        self.check_request("My name is [PERSON_1]. My email is [EMAIL_1].")
        self.assertTrue(result["response"] == "Hello Ravi Kumar.")
        self.assertEqual(result["entities_detected"], 2)
        self.assertEqual(result["entity_types"], ["EMAIL_ADDRESS", "PERSON"])

    def test_comparison_uses_one_execution_and_unicode_spans(self):
        text = "😀 Contact demo@example.com and test@example.com."
        generated = "  Reply to [EMAIL_1] and [EMAIL_2].\n"
        self.create.side_effect = [answer(generated)]
        data = self.envelope(self.send(text))
        self.assertEqual(data["redacted_message"], "😀 Contact [EMAIL_1] and [EMAIL_2].")
        self.check_request(data["redacted_message"])
        self.assertEqual(self.create.call_count, 1)
        self.assertEqual(data["ai_response"], generated)
        self.assertEqual(data["response"], "  Reply to demo@example.com and test@example.com.\n")
        self.assertEqual(data["offset_convention"], "unicode_code_points_half_open")
        self.assertEqual([text[s["start"]:s["end"]] for s in data["detection_spans"]],
                         ["demo@example.com", "test@example.com"])
        self.assertEqual(data["entities_detected"], 2)
        self.assertEqual(data["entities_masked"], 2)
        self.assertTrue(data["provider_submission_attempted"])
        self.assertEqual(data["processing_outcome"], "completed")
        self.assertNotIn("placeholder_mapping", data)
        for call in self.create.call_args_list:
            self.assertNotIn("demo@example.com", str(call))
            self.assertNotIn("test@example.com", str(call))

    def test_comparison_no_entities(self):
        data = self.envelope(self.send("Explain rain."))
        self.assertEqual(data["detection_spans"], [])
        self.assertEqual(data["entities_masked"], 0)
        self.assertEqual(data["redacted_message"], "Explain rain.")

    def test_duplicate_spans_count_one_mask(self):
        from pii_detector.services.detection_service import detect_pii
        detections = detect_pii(PRIVATE)
        with patch(SERVICE + "detect_pii", side_effect=[detections + detections, []]):
            data = self.envelope(self.send(PRIVATE))
        self.assertEqual(data["entities_detected"], 2)
        self.assertEqual(data["entities_masked"], 1)

    def test_overlap_blocks_without_intermediate_results(self):
        detections = [
            {"start": 0, "end": 16, "entity_type": "EMAIL_ADDRESS", "value": PRIVATE, "score": 1.0},
            {"start": 0, "end": 4, "entity_type": "PERSON", "value": "demo", "score": 1.0},
        ]
        with patch(SERVICE + "detect_pii", return_value=detections):
            self.envelope(self.send(PRIVATE), 500, "REDACTION_FAILED")
        self.sdk.assert_not_called()

    def test_ordinary_text_preserves_whitespace(self):
        text = "  Explain rain.\n  "
        data = self.envelope(self.send(text))
        self.check_request(text)
        self.assertEqual(data["response"], text)
        self.assertEqual(data["entities_detected"], 0)
        self.assertEqual(data["entity_types"], [])

    def test_missing_or_invalid_types(self):
        self.envelope(self.api.post(PROCESS, {}, format="json"), 400, "INVALID_INPUT")
        for value in ("", " \t\n", None, True, False, 0, 34.5, [], {}, "\x00"):
            self.envelope(self.send(value), 400, "INVALID_INPUT")
        self.sdk.assert_not_called()

    def test_length(self):
        self.envelope(self.send("item " * 400 + " "), 413, "INVALID_INPUT")
        self.sdk.assert_not_called()
        self.envelope(self.send("item " * 400))

    def test_parser_errors(self):
        for body in (b'{"message":', b"[]", b"false", b"null", b"\xff"):
            result = self.api.post(PROCESS, body, content_type="application/json")
            self.envelope(result, 400, "INVALID_INPUT")
        for media in ("text/plain", "application/x-www-form-urlencoded"):
            result = self.api.post(PROCESS, "message=hello", content_type=media)
            self.envelope(result, 415, "INVALID_INPUT")
        self.sdk.assert_not_called()

    def test_methods_negotiation_and_unknown_routes(self):
        for method in ("get", "put", "delete", "patch"):
            self.envelope(getattr(self.api, method)(PROCESS), 405, "INVALID_INPUT")
        self.envelope(self.api.post(HEALTH), 405, "INVALID_INPUT")
        self.envelope(self.api.get(HEALTH, HTTP_ACCEPT="text/html"), 406, "INVALID_INPUT")
        self.envelope(self.api.get("/api/v1/unknown/"), 404, "INVALID_INPUT")
        self.sdk.assert_not_called()

    def test_fail_closed(self):
        for target, code in (("detect_pii", "DETECTION_FAILED"), ("redact_message", "REDACTION_FAILED")):
            with patch(SERVICE + target, side_effect=RuntimeError(PRIVATE)):
                self.envelope(self.send(PRIVATE), 500, code)
        self.sdk.assert_not_called()

    def test_provider_error_excludes_local_preview(self):
        error = RuntimeError(PRIVATE + " offline-test-credential")
        error.status_code = 429
        self.create.side_effect = error
        self.envelope(self.send(PRIVATE), 429, "AI_PROVIDER_FAILED")
        self.check_request("[EMAIL_1]")

    def test_restoration_failure(self):
        self.create.side_effect = [answer("[EMAIL_1] [EMAIL_2]")]
        self.envelope(self.send(PRIVATE), 502, "RESTORATION_FAILED")
        self.assertEqual(self.create.call_count, 1)

    def test_no_sensitive_logs(self):
        stream = StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(MetadataFormatter())
        for channel in ("application", "security", "error"):
            logger = logging.getLogger("shield." + channel)
            logger.addHandler(handler)
            self.addCleanup(logger.removeHandler, handler)
        self.create.side_effect = [answer("secret-reply [EMAIL_1]"), RuntimeError(PRIVATE)]
        first = self.send("Contact demo@example.com.")
        self.envelope(first)
        self.envelope(self.send(PRIVATE), 502, "AI_PROVIDER_FAILED")
        self.envelope(self.send(False), 400, "INVALID_INPUT")
        logs = stream.getvalue()
        for marker in (PRIVATE, "secret-reply", "[EMAIL_1]", "offline-test-credential", "Contact"):
            self.assertFalse(marker in logs)
        self.assertIn(first["X-Request-ID"], logs)
        self.assertIn("AI_PROVIDER_FAILED", logs)
        self.assertIn("INVALID_INPUT", logs)

    def test_concurrent_requests(self):
        barrier = Barrier(2, timeout=20)

        def reply(**request):
            barrier.wait()
            return answer(request["input"])

        def submit(text):
            return authenticated().post(PROCESS, {"message": text}, format="json")

        self.create.side_effect = reply
        messages = (PRIVATE, "test@example.com")
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(submit, messages))
        self.assertNotEqual(results[0]["X-Request-ID"], results[1]["X-Request-ID"])
        for index, result in enumerate(results):
            self.assertTrue(self.envelope(result)["response"] == messages[index])
            self.check_request("[EMAIL_1]", index=index)

    def test_anonymous_processing_denied(self):
        response = self.client.post(PROCESS, {"message": PRIVATE}, content_type="application/json")
        self.envelope(response, 401, "AUTHENTICATION_REQUIRED")
        self.assertIn("Basic", response["WWW-Authenticate"])
        self.sdk.assert_not_called()

    def test_remote_clients_and_forwarded_requests_denied(self):
        for headers in ({"REMOTE_ADDR": "192.0.2.1"}, {"HTTP_X_FORWARDED_FOR": "127.0.0.1"}):
            for path in (PROCESS, "/api/docs/", "/api/redoc/", "/api/schema/"):
                self.envelope(self.api.get(path, **headers), 403, "ACCESS_DENIED")
            self.assertEqual(self.client.post("/process/", {"message": PRIVATE}, **headers).status_code, 403)
        self.sdk.assert_not_called()

    def test_health_check(self):
        response = self.client.get(HEALTH)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"service": "Privacy Shield", "status": "healthy",
                                           "version": "1.0"})
        self.assertIn("no-store", response["Cache-Control"])
        self.sdk.assert_not_called()

    def test_schema_and_local_documentation(self):
        response = self.client.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
        schema = json.loads(response.content)
        operation = schema["paths"][PROCESS]["post"]
        self.assertIn(HEALTH, schema["paths"])
        self.assertIn("application/json", operation["requestBody"]["content"])
        self.assertIn("401", operation["responses"])
        self.assertTrue(operation["security"])
        for path, asset in (("/api/docs/", "swagger-ui-dist/swagger-ui-bundle.js"),
                            ("/api/redoc/", "redoc/bundles/redoc.standalone.js")):
            page = self.client.get(path)
            self.assertContains(page, "/api/schema/")
            self.assertContains(page, asset)
            self.assertTrue(finders.find("drf_spectacular_sidecar/" + asset))
        self.sdk.assert_not_called()

    def test_existing_form_is_unchanged(self):
        self.check_success(self.post(PRIVATE), "[EMAIL_1]", {"EMAIL_ADDRESS": 1}, PRIVATE)


class AuthenticationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="fixture", password="synthetic-only")
        self.sdk = self.enterContext(patch("ai_gateway.services.gemini_service.genai.Client"))
        self.sdk.return_value.__enter__.return_value.interactions.create.return_value = answer("Done.")

    def test_basic_credentials(self):
        for password, status in (("incorrect", 401), ("synthetic-only", 200)):
            token = base64.b64encode(f"fixture:{password}".encode()).decode()
            response = self.client.post(PROCESS, {"message": PRIVATE}, content_type="application/json",
                                        HTTP_AUTHORIZATION="Basic " + token)
            self.assertEqual(response.status_code, status)
        self.sdk.assert_called_once()

    def test_session_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        client.get("/")
        for headers, status in (({}, 403), ({"HTTP_X_CSRFTOKEN": client.cookies["csrftoken"].value}, 200)):
            response = client.post(PROCESS, {"message": PRIVATE}, content_type="application/json", **headers)
            self.assertEqual(response.status_code, status)
        self.sdk.assert_called_once()
