"""Exercise installed handlers, redirecting only their file destinations."""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from io import StringIO
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import UUID

from django.test import Client

from privacy_shield.events import MetadataFormatter, logging_config, request_id
from privacy_shield.exceptions import DetectionOrRedactionError, MessageValidationError
from . import PipelineCase, answer

SERVICE = "ai_gateway.services.message_processing."
PRIVATE = "hidden@example.com"
ATTACK = 'Contact hidden@example.com.\r\n{"stage":"forged"}'
SECRET = "offline-test-credential"
CHANNELS = ("application", "security", "error")


class LoggingTests(PipelineCase):
    def setUp(self):
        super().setUp()
        # These database-free tests exercise logging, not analytics persistence.
        # Real writes and write-failure log privacy are covered by reports tests.
        self.enterContext(patch("reports.services.analytics.record_once"))
        self.directory = Path(self.enterContext(TemporaryDirectory())) / "logs"
        logging_config(self.directory)
        self.handlers = {}
        for name in CHANNELS:
            handler, = logging.getLogger("shield." + name).handlers
            self.handlers[name] = handler
            self.enterContext(patch.object(handler, "baseFilename", str(self.directory / f"{name}.log")))
            self.enterContext(patch.object(handler, "stream", None))
            self.addCleanup(self.close_stream, handler)

    @staticmethod
    def close_stream(handler):
        if handler.stream:
            handler.stream.close()

    def read(self, name):
        path = self.directory / f"{name}.log"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def check_clean(self):
        for channel in CHANNELS:
            for entry in self.read(channel):
                self.assertTrue(set(entry) <= {
                    "timestamp", "level", "stage", "error_code", "status", "request_id",
                    "duration_ms", "entity_count",
                })
                for marker in (PRIVATE, SECRET, "forged", "provider-secret", "AI-private",
                               "[EMAIL_1]", "placeholder_mapping", "Authorization", "Traceback"):
                    self.assertFalse(marker in json.dumps(entry))

    def test_configuration_creation_and_rotation(self):
        self.assertEqual({p.name for p in self.directory.iterdir()}, {n + ".log" for n in CHANNELS})
        for handler in self.handlers.values():
            self.assertIsInstance(handler, RotatingFileHandler)
            self.assertIsInstance(handler.formatter, MetadataFormatter)
            self.assertEqual(handler.maxBytes, 5 * 1024 * 1024)
            self.assertEqual(handler.backupCount, 5)
            self.assertEqual(handler.encoding.lower(), "utf-8")
        self.client.get("/health/")
        with patch.object(self.handlers["application"], "maxBytes", 1):
            self.client.get("/health/")
        self.assertTrue((self.directory / "application.log.1").is_file())
        self.assertEqual(len(self.read("application")), 1)

    def test_request_id_and_duration(self):
        for method, path in (("get", "/"), ("get", "/health/"), ("get", "/missing/"),
                             ("get", "/process/"), ("post", "/process/")):
            response = getattr(self.client, method)(path, HTTP_X_REQUEST_ID=SECRET)
            current = response["X-Request-ID"]
            self.assertEqual(UUID(current).version, 4)
            self.assertEqual(response.wsgi_request.request_id, UUID(current))
            entry = self.read("application")[-1]
            self.assertEqual(entry["request_id"], current)
            self.assertEqual(entry["status"], response.status_code)
            self.assertGreaterEqual(entry["duration_ms"], 0)
            self.assertIsNone(request_id.get())
        self.assertEqual(len({r["request_id"] for r in self.read("application")}), 5)
        self.assertFalse(self.read("error"))

    def test_concurrent_context_reaches_provider_and_resets(self):
        ready = Barrier(2, timeout=20)

        def reply(**kwargs):
            ready.wait()
            return answer(str(request_id.get()))

        def submit(_):
            response = Client().post("/process/", {"message": f"Contact {PRIVATE}."})
            return response, request_id.get()

        self.create.side_effect = reply
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, range(2)))
        ids = set()
        for response, after in results:
            self.assertIsNone(after)
            current = response["X-Request-ID"]
            ids.add(current)
            self.assertEqual(response.json()["ai_response"], current)
            records = [r for r in self.read("application") if r["request_id"] == current]
            self.assertEqual([r["stage"] for r in records], ["privacy", "request"])
        self.assertEqual(len(ids), 2)

    def test_multiline_content_and_credentials_never_logged(self):
        self.create.side_effect = [answer("AI-private [EMAIL_1]")]
        response = self.client.post("/process/?secret=" + SECRET, {"message": ATTACK},
                                    HTTP_AUTHORIZATION="Bearer " + SECRET)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(PRIVATE in response.json()["restored_response"])
        self.assertEqual(len(self.read("application")), 2)
        self.assertEqual(self.read("application")[0]["entity_count"], 1)
        self.assertFalse(self.read("security"))
        self.assertFalse(self.read("error"))
        self.check_clean()

    def test_forged_log_fields_and_library_traces(self):
        output = StringIO()
        with redirect_stderr(output):
            try:
                raise RuntimeError(SECRET)
            except RuntimeError:
                for name in ("shield.error", "django.server", "django.request", "django.security.csrf",
                             "google.genai", "httpx", "httpcore", "presidio-analyzer", "other.sdk"):
                    logging.getLogger(name).exception(ATTACK, extra={
                        "stage": SECRET, "error_code": SECRET, "request_id": PRIVATE,
                        "entity_count": PRIVATE, "duration_ms": SECRET, "Authorization": SECRET,
                    })
        self.assertFalse(output.getvalue())
        entry, = self.read("error")
        self.assertEqual(set(entry), {"timestamp", "level"})
        self.check_clean()

    def test_blocked_stages(self):
        for target, code in (
            (SERVICE + "detect_pii", "DETECTION_FAILED"),
            ("redactor.services.redaction_service.match_person_entities", "ENTITY_MATCHING_FAILED"),
            (SERVICE + "redact_message", "REDACTION_FAILED"),
            (SERVICE + "_validate_mapping", "PRIVACY_CHECK_FAILED"),
        ):
            fault = DetectionOrRedactionError if code == "PRIVACY_CHECK_FAILED" else RuntimeError
            with self.subTest(code=code), patch(target, side_effect=fault(ATTACK)):
                response = self.post(PRIVATE)
                self.assertEqual(response.status_code, 500)
                self.assertEqual(response["X-Error-Code"], code)
                for channel in CHANNELS:
                    row = self.read(channel)[-1]
                    self.assertEqual(row["error_code"], code)
                    self.assertEqual(row["request_id"], response["X-Request-ID"])
                self.assertFalse(PRIVATE in response.content.decode())
        self.sdk.assert_not_called()
        self.check_clean()

    def test_safe_provider_failure(self):
        self.create.side_effect = RuntimeError(f"provider-secret {SECRET} {PRIVATE}")
        response = self.post(PRIVATE)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response["X-Error-Code"], "AI_PROVIDER_FAILED")
        for marker in (PRIVATE, SECRET, "provider-secret"):
            self.assertFalse(marker in response.content.decode())
        self.assertEqual(self.read("error")[0]["stage"], "provider")
        self.assertFalse(self.read("security"))
        self.check_clean()

    def test_restoration_failure_never_retries(self):
        self.create.side_effect = [answer("AI-private [EMAIL_2]")]
        response = self.post(PRIVATE)
        self.assertEqual(response["X-Error-Code"], "RESTORATION_FAILED")
        self.assertEqual(self.create.call_count, 1)
        self.assertEqual(self.read("security")[0]["stage"], "restoration")
        self.check_clean()

    def test_safe_validation_and_unexpected_errors(self):
        for fault, status, code in ((MessageValidationError, 400, "INVALID_INPUT"),
                                    (RuntimeError, 500, "INTERNAL_SERVER_ERROR")):
            with patch("ai_gateway.views.process_message", side_effect=fault(ATTACK)):
                response = self.post(PRIVATE)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response["X-Error-Code"], code)
                self.assertFalse(PRIVATE in response.content.decode())
        self.check_clean()
        self.sdk.assert_not_called()

    def test_csrf_rejection(self):
        response = Client(enforce_csrf_checks=True).post("/process/", {"message": ATTACK},
                                                         HTTP_REFERER=SECRET)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response["X-Error-Code"], "ACCESS_DENIED")
        self.assertEqual(self.read("security")[0]["status"], 403)
        self.sdk.assert_not_called()
        self.check_clean()

    def test_disk_failure_does_not_dump_diagnostics(self):
        output = StringIO()
        with redirect_stderr(output), patch.object(self.handlers["application"], "_open",
                                                  side_effect=OSError(SECRET)):
            response = self.post(PRIVATE)
        self.assertEqual(response.status_code, 200)
        self.check_request("[EMAIL_1]")
        self.assertFalse(output.getvalue())

    def test_logging_failure_cannot_bypass_checks(self):
        with patch("logging.Logger.log", side_effect=OSError(SECRET)), patch(
            SERVICE + "detect_pii", side_effect=RuntimeError(ATTACK)
        ):
            response = self.post(PRIVATE)
        self.assertEqual(response["X-Error-Code"], "DETECTION_FAILED")
        self.assertEqual(response.status_code, 500)
        self.assertIsNone(request_id.get())
        self.sdk.assert_not_called()
