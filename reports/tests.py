import json
import re
from datetime import datetime
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase

from pii_detector.evaluation.evaluate import evaluate_samples, validate_dataset
from pii_detector.recognizers.indian import _valid_aadhaar, _valid_gstin
from reports.services.evaluation_report_service import build_report, format_report


def sample():
    return {
        "text": "Zed and Jo",
        "entities": [
            {"entity_type": "PERSON", "start": 0, "end": 3, "value": "Zed"},
            {"entity_type": "PERSON", "start": 8, "end": 10, "value": "Jo"},
        ],
    }


def fixture_scores():
    case = sample()
    address = "zed@example.org"
    email = {"entity_type": "EMAIL_ADDRESS", "start": 0, "end": len(address), "value": address}

    def predict(text):
        first = case["entities"][0]
        return [first] if text == case["text"] else [email, {**first, "value": "zed"}]

    return evaluate_samples([case, {"text": address, "entities": [email]}], predict)


class MetricTests(SimpleTestCase):
    def test_micro_counts_and_categories(self):
        result = fixture_scores()
        self.assertEqual(result["samples"], 2)
        self.assertEqual(result["expected_entities"], 3)
        self.assertEqual(result["detected_entities"], 3)
        self.assertEqual(result["true_positives"], 2)
        self.assertEqual(result["false_positives"], 1)
        self.assertEqual(result["false_negatives"], 1)
        for key in ("precision", "recall", "f1"):
            self.assertAlmostEqual(result[key], 2 / 3)
            self.assertEqual(result["categories"]["PERSON"][key], 0.5)
            self.assertEqual(result["categories"]["EMAIL_ADDRESS"][key], 1.0)

    def test_duplicate_predictions_and_distinct_messages(self):
        case = sample()
        scores = evaluate_samples([case, case], lambda _: [case["entities"][0]] * 3)
        self.assertEqual(scores["detected_entities"], 2)
        self.assertEqual(scores["true_positives"], 2)
        self.assertEqual(scores["precision"], 1)
        self.assertEqual(scores["recall"], 0.5)
        self.assertAlmostEqual(scores["f1"], 2 / 3)

    def test_wrong_type_or_boundary_counts_as_miss_and_extra(self):
        case = sample()
        first, second = case["entities"]
        for change in ({"entity_type": "IP_ADDRESS"}, {"start": 1}, {"end": 4}):
            result = evaluate_samples([case], lambda _: [{**first, **change}, second])
            self.assertEqual(result["true_positives"], 1)
            self.assertEqual(result["false_negatives"], 1)
            self.assertEqual(result["false_positives"], 1)
            self.assertEqual(result["categories"]["PERSON"]["false_negatives"], 1)
            if "entity_type" in change:
                self.assertEqual(result["categories"]["IP_ADDRESS"]["false_positives"], 1)

    def test_empty_and_zero_denominators(self):
        clean = {"text": "Dry weather", "entities": []}
        for cases in ([], [clean], [sample()]):
            scores = evaluate_samples(cases, lambda _: [])
            self.assertEqual(scores["samples"], len(cases))
            for key in ("precision", "recall", "f1"):
                self.assertEqual(scores[key], 0)
        scores = evaluate_samples([clean], lambda _: [sample()["entities"][0]])
        self.assertEqual(scores["false_positives"], 1)
        self.assertEqual(scores["recall"], 0)
        self.assertEqual(scores["f1"], 0)

    def test_invalid_labels_are_rejected_without_echo(self):
        for change in ({"start": -1}, {"start": False}, {"end": 0}, {"end": 50},
                       {"value": "secret"}, {"entity_type": "secret"}, {"start": 1}):
            case = sample()
            case["entities"][0].update(change)
            with self.assertRaises(ValueError) as error:
                validate_dataset([case])
            self.assertNotIn("secret", str(error.exception))
            self.assertNotIn("Zed", str(error.exception))
        case = sample()
        case["entities"] *= 2
        with self.assertRaises(ValueError):
            validate_dataset([case])

    def test_bundled_data_quality(self):
        path = Path(__file__).resolve().parents[1] / "pii_detector/evaluation/dataset.json"
        cases = json.loads(path.read_text(encoding="utf-8"))
        validate_dataset(cases)
        self.assertGreaterEqual(len(cases), 50)
        self.assertEqual(len({case["text"] for case in cases}), len(cases))
        for case in cases:
            for label in case["entities"]:
                value = label["value"]
                kind = label["entity_type"]
                if kind == "IN_AADHAAR":
                    self.assertTrue(_valid_aadhaar(value))
                elif kind == "IN_GSTIN":
                    self.assertTrue(_valid_gstin(value))
                elif kind == "CREDIT_CARD":
                    digits = list(map(int, reversed(re.sub(r"[- ]", "", value))))
                    doubled = sum(2 * d - 9 if d > 4 else 2 * d for d in digits[1::2])
                    self.assertEqual((sum(digits[::2]) + doubled) % 10, 0)


@patch("reports.services.evaluation_report_service.evaluate", side_effect=fixture_scores)
class ReportTests(SimpleTestCase):
    def test_report_summary_and_timestamp(self, evaluate):
        report = build_report()
        self.assertIsNotNone(datetime.fromisoformat(report["evaluated_at"]).tzinfo)
        self.assertEqual(report["dataset_size"], 2)
        self.assertEqual(report["categories_requiring_improvement"], ["PERSON"])
        self.assertIn("missed 1", report["summary"])
        self.assertIn("Overall (micro)", format_report(report))

    def test_commands_are_aggregate_only(self, evaluate):
        for args in ([], ["--json"]):
            output = StringIO()
            call_command("evaluate_pii", *args, stdout=output)
            rendered = output.getvalue()
            self.assertNotIn("Zed", rendered)
            self.assertNotIn("zed@example.org", rendered)
            self.assertNotIn("Jo", rendered)
            self.assertNotIn('"value"', rendered)
            self.assertIn("PERSON", rendered)
            if args:
                report = json.loads(rendered)
                self.assertEqual(report["overall"]["true_positives"], 2)
                self.assertEqual(report["categories"]["PERSON"]["false_negatives"], 1)
