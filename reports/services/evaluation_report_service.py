"""Format aggregate evaluation results without handling messages or values."""

from datetime import datetime, timezone

from pii_detector.evaluation.evaluate import evaluate


def build_report():
    scores = evaluate()
    categories = scores.pop("categories")
    size = scores.pop("samples")
    improvements = [
        name for name, row in categories.items()
        if row["false_negatives"] or row["false_positives"]
    ]
    return {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_size": size,
        "overall": scores,
        "categories": categories,
        "categories_requiring_improvement": improvements,
        "summary": (
            f"Across {size} labelled synthetic messages, the detector matched "
            f"{scores['true_positives']} entities exactly, missed {scores['false_negatives']} "
            f"and produced {scores['false_positives']} incorrect detections."
        ),
    }


def format_report(report):
    def row(name, data):
        return (
            f"{name:<18} {data['expected_entities']:>5} {data['detected_entities']:>5}"
            f" {data['true_positives']:>4} {data['false_positives']:>4} {data['false_negatives']:>4}"
            f" {data['precision']:>10.2%} {data['recall']:>8.2%} {data['f1']:>8.2%}"
        )

    return "\n".join([
        f"PII evaluation (exact spans) | {report['evaluated_at']}",
        report["summary"],
        "",
        f"{'Category':<18}   Exp   Det   TP   FP   FN  Precision   Recall       F1",
        *(row(name, data) for name, data in report["categories"].items()),
        row("Overall (micro)", report["overall"]),
        "",
        "Review: " + (", ".join(report["categories_requiring_improvement"]) or "none"),
    ])
