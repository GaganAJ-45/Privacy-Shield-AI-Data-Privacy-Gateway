"""Local exact-span evaluation. Only aggregate metrics leave this module."""

import json
from collections import Counter
from pathlib import Path

from pii_detector.services.detection_service import SUPPORTED_ENTITY_TYPES, detect_pii


def _span(item, text, index, *, labelled):
    if isinstance(item, dict):
        kind, start, end = (item.get(key) for key in ("entity_type", "start", "end"))
        if (kind in SUPPORTED_ENTITY_TYPES and type(start) is int and type(end) is int
                and 0 <= start < end <= len(text)
                and (not labelled or item.get("value") == text[start:end])):
            return kind, start, end
    source = "label" if labelled else "prediction"
    raise ValueError(f"Invalid {source} in sample {index}.")


def validate_dataset(samples):
    """Validate all labels before running inference. Never echo source data."""
    if not isinstance(samples, list):
        raise ValueError("Expected a list of samples.")
    for index, sample in enumerate(samples, 1):
        if (not isinstance(sample, dict) or not isinstance(sample.get("text"), str)
                or not isinstance(sample.get("entities"), list)):
            raise ValueError(f"Invalid sample {index}.")
        labels = sample["entities"]
        spans = {_span(item, sample["text"], index, labelled=True) for item in labels}
        if len(spans) != len(labels):
            raise ValueError(f"Duplicate label in sample {index}.")


def _metrics(tp, fp, fn):
    expected, detected = tp + fn, tp + fp
    return {
        "expected_entities": expected,
        "detected_entities": detected,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": tp / detected if detected else 0.0,
        "recall": tp / expected if expected else 0.0,
        "f1": 2 * tp / (expected + detected) if expected + detected else 0.0,
    }


def evaluate_samples(samples, detector=detect_pii):
    """Deduplicate within a message only. Pool counts before computing ratios."""
    validate_dataset(samples)
    tp, fp, fn = Counter(), Counter(), Counter()
    for index, sample in enumerate(samples, 1):
        text = sample["text"]
        expected = {(e["entity_type"], e["start"], e["end"]) for e in sample["entities"]}
        predicted = {_span(e, text, index, labelled=False) for e in detector(text)}
        tp.update(kind for kind, _, _ in expected & predicted)
        fp.update(kind for kind, _, _ in predicted - expected)
        fn.update(kind for kind, _, _ in expected - predicted)

    return {
        "samples": len(samples),
        **_metrics(tp.total(), fp.total(), fn.total()),
        "categories": {
            kind: _metrics(tp[kind], fp[kind], fn[kind])
            for kind in sorted(SUPPORTED_ENTITY_TYPES)
        },
    }


def evaluate(dataset_path: Path | None = None) -> dict:
    path = dataset_path or Path(__file__).with_name("dataset.json")
    return evaluate_samples(json.loads(path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
