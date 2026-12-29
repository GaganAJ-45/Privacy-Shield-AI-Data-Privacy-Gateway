"""Inject local faults or SDK failures through the real form endpoint."""

import os
from types import SimpleNamespace
from unittest.mock import patch

from redactor.services.redaction_service import redact_message
from restoration.services.restoration_service import restore_response

from . import PipelineCase, answer

SERVICE = "ai_gateway.services.message_processing."
EMAIL = "fixture@example.com"
MESSAGE = f"Contact {EMAIL}."
PREVIEW = "Contact [EMAIL_1]."
SPAN = dict(entity_type="EMAIL_ADDRESS", start=8, end=8 + len(EMAIL), value=EMAIL, score=.95)
DETAIL = f"private-provider-detail offline-test-credential {MESSAGE}"


def failure(status):
    error = RuntimeError(DETAIL)
    error.status_code = status
    return error


class LocalFailures(PipelineCase):
    def blocked(self):
        response = self.post(MESSAGE)
        self.sdk.assert_not_called()
        self.assertEqual(response.status_code, 500)
        self.assertTrue(response.json() == {
            "error": "Local privacy checks could not validate this message, so it was not sent."
        })

    def test_detector_faults(self):
        for result in (RuntimeError(DETAIL), None, {}, [None]):
            with patch(SERVICE + "detect_pii", side_effect=[result]):
                self.blocked()

    def test_overlapping_spans(self):
        overlap = dict(SPAN, entity_type="PERSON", end=15, value=EMAIL[:7])
        with patch(SERVICE + "detect_pii", return_value=[SPAN, overlap]):
            self.blocked()

    def test_redactor_faults(self):
        for result in (RuntimeError(DETAIL), {"redaction_success": False}, None):
            with patch(SERVICE + "redact_message", side_effect=[result]):
                self.blocked()

    def test_invalid_mapping_before_dispatch(self):
        for index, mapping in enumerate((None, {}, {"[EMAIL_1]": ""},
                                         {"[EMAIL_1]": "other"}, {"bad": EMAIL})):
            with self.subTest(case=index):
                self.sdk.reset_mock()
                result = redact_message(MESSAGE, [SPAN])
                result["placeholder_mapping"] = mapping
                with patch(SERVICE + "redact_message", return_value=result):
                    self.blocked()

    def test_residual_value_even_when_rescan_misses_it(self):
        result = redact_message(MESSAGE, [SPAN])
        result["redacted_message"] += EMAIL
        with patch(SERVICE + "redact_message", return_value=result), patch(
            SERVICE + "detect_pii", side_effect=[[SPAN], []]
        ):
            self.blocked()

    def test_rescan_raises_invalid_or_finds_pii(self):
        for result in (RuntimeError(DETAIL), None, [SPAN]):
            with patch(SERVICE + "detect_pii", side_effect=[[SPAN], result]) as detector:
                self.blocked()
                self.assertEqual(detector.call_count, 2)
                self.assertTrue(detector.call_args.args == (PREVIEW,))


class ProviderFailures(PipelineCase):
    def preview_error(self, status, fragment, attempts=1):
        response = self.post(MESSAGE)
        self.assertEqual(response.status_code, status)
        data = response.json()
        error = data.pop("error")
        self.assertTrue(fragment in error)
        for secret in (EMAIL, "private-provider-detail", "offline-test-credential"):
            self.assertFalse(secret in error)
        self.assertTrue(data == {
            "redacted_message": PREVIEW, "total_detected_entities": 1,
            "detected_categories": [{"entity_type": "EMAIL_ADDRESS", "count": 1}],
        })
        self.assertEqual(self.create.call_count, attempts)
        for i, model in enumerate(("primary", "fallback")[:attempts]):
            self.check_request(PREVIEW, model, i)
        self.create.reset_mock()

    def test_missing_credentials(self):
        with patch.dict(os.environ, GEMINI_API_KEY=""):
            self.preview_error(503, "not configured", 0)
            self.sdk.assert_not_called()

    def test_authentication_and_quota(self):
        for status in (401, 403):
            self.create.side_effect = failure(status)
            self.preview_error(503, "denied access")
        self.create.side_effect = failure(429)
        self.preview_error(429, "rate or usage limit")

    def test_fallback_exhaustion(self):
        for error in (TimeoutError(DETAIL), failure(503), failure(504)):
            self.create.side_effect = error
            self.preview_error(503, "timed out", 2)

    def test_fallback_restores_once(self):
        self.create.side_effect = [failure(503), answer(PREVIEW)]
        self.check_success(self.post(MESSAGE), PREVIEW, {"EMAIL_ADDRESS": 1}, MESSAGE, model="fallback")
        self.assertEqual(self.create.call_count, 2)
        self.check_request(PREVIEW, "primary", 0)
        self.check_request(PREVIEW, "fallback", 1)

    def test_disabled_or_identical_fallback(self):
        self.create.side_effect = TimeoutError(DETAIL)
        for model in ("", "primary"):
            with patch.dict(os.environ, GEMINI_FALLBACK_MODEL=model):
                self.preview_error(503, "timed out")

    def test_invalid_replies_and_unexpected_exception(self):
        for reply in (answer("  "), answer(None), answer(42), None,
                      SimpleNamespace(status="failed", output_text=DETAIL),
                      SimpleNamespace(output_text=DETAIL), RuntimeError(DETAIL)):
            with self.subTest(shape=type(reply).__name__):
                self.create.reset_mock()
                self.create.side_effect = [reply]
                self.preview_error(502, "could not complete")


class RestorationFailures(PipelineCase):
    def rejected(self):
        response = self.post(MESSAGE)
        self.assertEqual(self.create.call_count, 1)
        self.check_request(PREVIEW)
        self.assertEqual(response.status_code, 502)
        self.assertTrue(response.json() == {
            "error": "The response could not be restored safely.", "restoration_success": False,
        })
        self.create.reset_mock()

    def test_unknown_and_damaged_tokens_after_valid_token(self):
        for token in ("[EMAIL_2]", "[EMAIL_bad]", "[EMAIL_1"):
            self.create.side_effect = [answer("[EMAIL_1] then " + token)]
            self.rejected()

    def test_mapping_damaged_at_restoration(self):
        with patch(SERVICE + "restore_response", side_effect=lambda reply, _: restore_response(reply, {})):
            self.rejected()

    def test_unexpected_restoration_exception(self):
        with patch(SERVICE + "restore_response", side_effect=RuntimeError(DETAIL)):
            self.rejected()
