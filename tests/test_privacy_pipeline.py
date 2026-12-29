"""Compare actual outbound coverage with independent, immutable ground truth."""

import json
import re
from collections import Counter
from pathlib import Path

from pii_detector.evaluation.evaluate import validate_dataset
from pii_detector.services.detection_service import detect_pii

from . import PipelineCase

DATA = Path(__file__).resolve().parents[1] / "pii_detector" / "evaluation"
TOKEN = re.compile(r"\[[A-Z_]+_[1-9][0-9]*\]")


def positions(spans):
    return {i for span in spans for i in range(span["start"], span["end"])}


class PipelineAudit(PipelineCase):
    def audit(self, sample):
        text, labels = sample["text"], sample["entities"]
        self.create.reset_mock()
        response = self.post(text)
        data = response.json()
        if not self.create.called:
            self.assertEqual(response.status_code, 500)
            self.assertTrue(data == {
                "error": "Local privacy checks could not validate this message, so it was not sent."
            })
            return {"blocked"}

        self.assertEqual(self.create.call_count, 1)
        sent = self.create.call_args.kwargs["input"]
        self.check_request(sent)
        # Reconstruct the actual substitutions before comparing character sets.
        # Predictions describe what was removed, never what *should* be removed.
        spans = detect_pii(text)
        tokens = TOKEN.findall(sent)
        self.assertEqual(len(tokens), len(spans))
        reconstructed = text
        originals = {}
        for token, span in zip(tokens, spans):
            originals.setdefault(token, text[span["start"]:span["end"]])
        for token, span in reversed(list(zip(tokens, spans))):
            reconstructed = reconstructed[:span["start"]] + token + reconstructed[span["end"]:]
        self.assertTrue(reconstructed == sent)
        required, removed = positions(labels), positions(spans)
        outcomes = set()
        if required - removed or any(e["value"] in sent for e in labels):
            outcomes.add("exposure")
        if removed - required:
            outcomes.add("over")
        if response.status_code == 502 and data.get("restoration_success") is False:
            self.assertEqual(set(data), {"error", "restoration_success"})
            self.assertTrue("[[GSTIN_1]]" in sent)
            return outcomes | {"restoration_failure"}

        self.assertEqual(response.status_code, 200)
        expected = TOKEN.sub(lambda match: originals[match.group()], sent)
        if "over" in outcomes:
            self.assertTrue(text == data.get("restored_response"))
        if data.get("restored_response") != expected:
            outcomes.add("restoration_failure")
        counts = Counter(span["entity_type"] for span in spans)
        self.check_success(response, sent, counts, expected)
        return outcomes | {"success"}

    def run_dataset(self, name, size):
        samples = json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))
        validate_dataset(samples)
        self.assertEqual(len(samples), size)
        results = {}
        for number, sample in enumerate(samples, 1):
            with self.subTest(dataset=name, number=number):
                results[number] = self.audit(sample)
        totals = Counter(event for events in results.values() for event in events)
        print(name, {key: totals[key] for key in (
            "success", "blocked", "exposure", "over", "restoration_failure"
        )})
        self.assertEqual(totals["exposure"], 0)
        return {i: events for i, events in results.items() if events != {"success"}}

    def test_original(self):
        # Source brackets around a GSTIN produce a forbidden nested token
        # in the echo. Preserve the existing strict restoration contract.
        self.assertEqual(self.run_dataset("dataset", 64), {38: {"restoration_failure"}})

    def test_holdout(self):
        self.assertEqual(self.run_dataset("holdout", 36), {
            7: {"success", "over"}, 9: {"blocked"}, 28: {"success", "over"},
        })
