"""Observed stage outcomes with real local services and a disconnected provider."""
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from tests import PipelineCase, answer
from tests.test_api import authenticated, PROCESS, PRIVATE, SERVICE
from privacy_shield.processing_trace import STAGE_IDS, public_stages


class PipelineDisplayTests(PipelineCase):
    def send(self, message=PRIVATE):
        return authenticated().post(PROCESS, {"message": message}, format="json")

    def stages(self, response):
        self.assertIn("no-store", response["Cache-Control"])
        rows = response.json()["pipeline_stages"]
        self.assertEqual(public_stages(rows), rows)
        self.assertEqual([row["stage"] for row in rows], list(STAGE_IDS))
        for row in rows:
            self.assertLessEqual(set(row), {"stage", "outcome", "duration_ms"})
            if "duration_ms" in row:
                self.assertGreaterEqual(row["duration_ms"], 0)
        self.assertNotIn(PRIVATE, str(rows))
        return {row["stage"]: row["outcome"] for row in rows}

    def test_success_observed_once_and_no_entities_still_runs_matcher(self):
        for text in (PRIVATE, "Explain rain."):
            self.create.reset_mock()
            response = self.send(text)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(set(self.stages(response).values()), {"completed"})
            self.assertEqual(self.create.call_count, 1)
            if text == PRIVATE:
                self.check_request("[EMAIL_1]")

    def test_detection_and_redaction_fail_closed(self):
        for target, stage in (("detect_pii", "detection"), ("redact_message", "redaction")):
            with patch(SERVICE + target, side_effect=RuntimeError(PRIVATE)):
                response = self.send()
            self.assertEqual(response.status_code, 500)
            rows = self.stages(response)
            self.assertEqual(rows[stage], "failed")
            self.assertEqual(rows["ai_generation"], "not_reached")
            self.assertEqual(rows["restoration"], "not_reached")
        self.sdk.assert_not_called()

    def test_matching_failure_marks_enclosing_redaction_unconfirmed(self):
        with patch("redactor.services.redaction_service.match_person_entities", side_effect=RuntimeError(PRIVATE)):
            response = self.send()
        rows = self.stages(response)
        self.assertEqual(response.json()["error"]["code"], "ENTITY_MATCHING_FAILED")
        self.assertEqual(rows["detection"], "completed")
        self.assertEqual(rows["entity_matching"], "failed")
        self.assertEqual(rows["redaction"], "unknown")
        self.assertEqual(rows["privacy_validation"], "not_reached")
        self.sdk.assert_not_called()

    def test_secondary_privacy_failure_never_calls_provider(self):
        from pii_detector.services.detection_service import detect_pii
        detections = detect_pii(PRIVATE)
        with patch(SERVICE + "detect_pii", side_effect=[detections, detections]):
            response = self.send()
        rows = self.stages(response)
        self.assertEqual(rows["redaction"], "completed")
        self.assertEqual(rows["entity_matching"], "completed")
        self.assertEqual(rows["privacy_validation"], "failed")
        self.assertEqual(rows["ai_generation"], "not_reached")
        self.sdk.assert_not_called()

    def test_provider_failure_does_not_reach_restoration(self):
        self.create.side_effect = RuntimeError(PRIVATE)
        response = self.send()
        rows = self.stages(response)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(rows["privacy_validation"], "completed")
        self.assertEqual(rows["ai_generation"], "failed")
        self.assertEqual(rows["restoration"], "not_reached")
        self.assertNotIn("data", response.json())

    def test_restoration_failure_excludes_partial_content(self):
        self.create.side_effect = [answer("[EMAIL_bad]")]
        response = self.send()
        rows = self.stages(response)
        self.assertEqual(rows["ai_generation"], "completed")
        self.assertEqual(rows["restoration"], "failed")
        self.assertEqual(response.json()["error"]["code"], "RESTORATION_FAILED")
        self.assertNotIn(PRIVATE, str(response.json()))
        self.assertNotIn("data", response.json())

    def test_early_rejection_has_no_observed_pipeline(self):
        response = self.send("")
        self.assertNotIn("pipeline_stages", response.json())
        self.sdk.assert_not_called()

    def test_failed_attempt_does_not_seed_following_or_concurrent_requests(self):
        with patch(SERVICE + "detect_pii", side_effect=RuntimeError()):
            self.assertEqual(self.stages(self.send())["detection"], "failed")
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(self.send, ["Explain rain.", "Explain clouds."]))
        for response in responses:
            self.assertEqual(set(self.stages(response).values()), {"completed"})
        self.assertNotEqual(responses[0].json()["request_id"], responses[1].json()["request_id"])

    def test_allowlist_rejects_malformed_metadata(self):
        self.assertIsNone(public_stages([{"stage": [], "outcome": []}]))
        rows = [{"stage": stage, "outcome": "completed", "message": PRIVATE} for stage in STAGE_IDS]
        self.assertNotIn(PRIVATE, str(public_stages(rows)))
