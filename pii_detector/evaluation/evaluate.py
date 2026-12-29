"""Run exact entity-type and span evaluation on the bundled labelled samples.

Only aggregate counts and scores are printed; sample messages and detected
values are never written to standard output or logged.
"""

import json
from pathlib import Path

from pii_detector.services.detection_service import detect_pii


def evaluate(dataset_path: Path | None = None) -> dict[str, int | float]:
    """Return aggregate exact-match metrics for the labelled JSON dataset."""
    path = dataset_path or Path(__file__).with_name("dataset.json")
    samples = json.loads(path.read_text(encoding="utf-8"))
    true_positives = false_positives = false_negatives = 0

    for sample in samples:
        expected = {
            (item["entity_type"], item["start"], item["end"])
            for item in sample["entities"]
        }
        predicted = {
            (item["entity_type"], item["start"], item["end"])
            for item in detect_pii(sample["text"])
        }
        true_positives += len(expected & predicted)
        false_positives += len(predicted - expected)
        false_negatives += len(expected - predicted)

    precision = true_positives / (true_positives + false_positives) if true_positives + false_positives else 0.0
    recall = true_positives / (true_positives + false_negatives) if true_positives + false_negatives else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "samples": len(samples),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
