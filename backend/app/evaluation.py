import argparse
import json
from collections import defaultdict
from pathlib import Path
from time import perf_counter

from .config import ROOT
from .demo_data import CURRENT_PERIOD, csv_bytes, generate, month_offset
from .detection import review_records
from .payroll import normalize, read_workbook, suggest
from .rules import catalog
from .runs import history_context


def records(period, count, planted):
    rows, truth = generate(period, count, planted)
    sheet = read_workbook("benchmark.csv", csv_bytes(rows))["CSV"]
    return normalize(sheet, suggest(sheet["headers"]), period), truth


def metrics(name, predicted, labels, total):
    tp = len(predicted & labels)
    fp = len(predicted - labels)
    fn = len(labels - predicted)
    tn = total - tp - fp - fn
    return {
        "mode": name,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "true_negatives": tn,
        "accuracy": round(100 * (tp + tn) / total, 2),
        "precision": round(100 * tp / max(tp + fp, 1), 2),
        "recall": round(100 * tp / max(tp + fn, 1), 2),
        "f1": round(100 * 2 * tp / max(2 * tp + fp + fn, 1), 2),
        "false_positive_rate": round(100 * fp / max(fp + tn, 1), 2),
    }


def evaluate_dataset(sizes):
    rules = [{**rule, "version": 1} for rule in catalog()]
    performance = []
    results = {}
    for count in sizes:
        reference, _ = records(month_offset(CURRENT_PERIOD, -1), count, False)
        input_start = perf_counter()
        rows, truth = records(CURRENT_PERIOD, count, True)
        parse_ms = round((perf_counter() - input_start) * 1000)
        alternatives = defaultdict(set)
        analysis_start = perf_counter()
        events, _ = review_records(rows, rules, history_context(reference), reference, evaluation=alternatives)
        analysis_ms = round((perf_counter() - analysis_start) * 1000)
        labels = {row["source_row"] for row in truth}
        predictions = {row["source_row"] for row, _ in events}
        rules_only = {row["source_row"] for row, event in events if event["kind"] in {"rule", "validation"}}
        performance.append(
            {
                "records": count,
                "parse_and_normalize_ms": parse_ms,
                "inference_and_rules_ms": analysis_ms,
                "findings": len(events),
                "planted_records": len(labels),
            }
        )
        if count == 300:
            clean, _ = records(CURRENT_PERIOD, count, False)
            clean_events, _ = review_records(clean, rules, history_context(reference), reference)
            results = {
                "dataset": "300 fictional payroll records with separately recorded planted source rows and a prior-month reference.",
                "total": count,
                "positive_records": len(labels),
                "clean_control_flagged_records": len({row["source_row"] for row, _ in clean_events}),
                "candidates": [
                    metrics("Rules and validation", rules_only, labels, count),
                    *(
                        metrics(name, alternatives[name], labels, count)
                        for name in ("Statistical", "Isolation Forest", "Local Outlier Factor", "ML consensus")
                    ),
                    metrics("Hybrid", predictions, labels, count),
                ],
                "missed_categories": sorted(
                    {row["category"] for row in truth if row["source_row"] not in predictions}
                ),
                "by_category": [
                    {
                        "category": category,
                        "planted": sum(row["category"] == category for row in truth),
                        "detected": sum(
                            row["category"] == category and row["source_row"] in predictions for row in truth
                        ),
                    }
                    for category in sorted({row["category"] for row in truth})
                ],
            }
    return {**results, "performance": performance}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "evaluation.json")
    args = parser.parse_args()
    result = evaluate_dataset([300, 1000, 5000, 10000])
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
