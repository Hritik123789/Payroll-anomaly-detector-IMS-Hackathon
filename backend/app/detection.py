import os
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from time import perf_counter

import numpy as np
from joblib import dump
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor

from .payroll import amount
from .rules import contexts, evaluate

MODEL_VERSION = "hybrid-1"
RISK_POINTS = {"low": 20, "moderate": 40, "high": 65, "critical": 90}
FEATURES = (
    "Overtime hours",
    "Overtime / basic",
    "Deductions / gross",
    "Bonus / gross",
    "Net / gross",
    "Basic salary change",
    "Role-adjusted basic",
    "Leave balance",
)


def severity(score):
    return "critical" if score >= 75 else "high" if score >= 50 else "moderate" if score >= 25 else "low"


def number(value):
    return float(value) if value is not None else np.nan


def ratio(values, numerator, denominator):
    a, b = number(values.get(numerator)), number(values.get(denominator))
    return a / b if np.isfinite(b) and b > 0 else np.nan


def feature_matrix(records, histories, reference=None):
    groups = defaultdict(list)
    for row in reference if reference else records:
        v = row["values"]
        if v.get("basic_salary") is not None:
            groups[(v.get("department"), v.get("designation"))].append(number(v["basic_salary"]))
    medians = {key: np.median(values) for key, values in groups.items() if len(values) >= 8}
    features = []
    for row in records:
        v = row["values"]
        previous = number(histories.get(v.get("employee_id"), {}).get("basic_salary"))
        basic = number(v.get("basic_salary"))
        group = medians.get((v.get("department"), v.get("designation")), np.nan)
        features.append(
            [
                number(v.get("overtime_hours")),
                ratio(v, "overtime_amount", "basic_salary"),
                ratio(v, "total_deductions", "gross_salary"),
                ratio(v, "bonus", "gross_salary"),
                ratio(v, "net_salary", "gross_salary"),
                (basic / previous - 1) if previous > 0 else np.nan,
                (basic / group - 1) if group > 0 else np.nan,
                number(v.get("leave_balance")),
            ]
        )
    return np.asarray(features, dtype=float)


def model_flags(records, histories, reference, sensitivity=1.0, evaluation=None, artifact=None):
    valid = [row for row in records if not row["errors"]]
    reference = [row for row in reference if not row["errors"]]
    training = reference if len(reference) >= 50 else valid
    meta = {
        "version": MODEL_VERSION,
        "reference_records": len(training),
        "mode": "historical" if training is reference else "exploratory",
        "features": list(FEATURES),
        "isolation_forest": False,
        "local_outlier_factor": False,
        "sensitivity": sensitivity,
    }
    if len(valid) < 20 or len(training) < 30:
        return [], meta
    baseline = feature_matrix(training, {} if training is reference else histories, training)
    observed = feature_matrix(valid, histories, training)
    columns = np.isfinite(baseline).sum(axis=0) >= 12
    if not columns.any():
        return [], meta
    names = np.asarray(FEATURES)[columns]
    baseline, observed = baseline[:, columns], observed[:, columns]
    median = np.nanmedian(baseline, axis=0)
    baseline = np.where(np.isfinite(baseline), baseline, median)
    unavailable = ~np.isfinite(observed)
    observed = np.where(unavailable, median, observed)
    q1, q3 = np.quantile(baseline, [0.25, 0.75], axis=0)
    iqr = q3 - q1
    mad = np.median(np.abs(baseline - median), axis=0)
    scale = np.where(mad > 0.00001, 1.4826 * mad, np.where(iqr > 0.00001, iqr / 1.349, np.inf))
    z = np.abs(observed - median) / scale
    z[unavailable] = 0
    z[:, np.isin(names, ["Deductions / gross", "Net / gross"])] = 0
    iqr_outside = (iqr > 0.00001) & ((observed < q1 - 3 * iqr) | (observed > q3 + 3 * iqr)) & ~unavailable

    model = IsolationForest(n_estimators=80, max_samples=min(512, len(baseline)), random_state=42, n_jobs=1)
    model.fit(baseline)
    reference_if = -model.score_samples(baseline)
    isolation = -model.score_samples(observed)
    meta["isolation_forest"] = True
    scores = np.searchsorted(np.sort(reference_if), isolation, side="right") / len(reference_if)
    isolation_limit = np.quantile(reference_if, 0.995) + 0.012 / sensitivity
    local = LocalOutlierFactor(n_neighbors=min(25, len(training) - 1), novelty=True, n_jobs=1)
    local.fit(baseline)
    local_scores = -local.score_samples(observed)
    local_limit = np.quantile(-local.negative_outlier_factor_, 0.995)
    meta["local_outlier_factor"] = True
    if artifact:
        path = Path(artifact)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        dump(
            {"version": MODEL_VERSION, "features": names, "median": median, "isolation": model, "local": local},
            tmp,
            compress=3,
        )
        os.replace(tmp, path)
        meta["artifact_saved"] = True
    meta["drift"] = [
        {
            "feature": str(name),
            "reference_median": round(float(median[i]), 5),
            "current_median": round(float(np.median(observed[:, i])), 5),
        }
        for i, name in enumerate(names)
    ]
    events = []
    for index, row in enumerate(valid):
        top = np.argsort(z[index])[-3:][::-1]
        extreme = bool(np.any(iqr_outside[index] & (z[index] >= 5.5 / sensitivity)))
        isolation_outlier = scores[index] >= 0.985 and isolation[index] > isolation_limit
        local_outlier = local_scores[index] > local_limit * 1.15
        flagged = isolation_outlier and (local_outlier or extreme)
        if evaluation is not None:
            for name, condition in (
                ("Statistical", extreme),
                ("Isolation Forest", isolation_outlier),
                ("Local Outlier Factor", local_outlier),
                ("ML consensus", flagged),
            ):
                if condition:
                    evaluation[name].add(row["source_row"])
        if extreme or flagged:
            events.append(
                (
                    row,
                    {
                        "kind": "ml" if flagged else "statistical",
                        "title": f"Unusual {str(names[top[0]]).lower()}"
                        if extreme
                        else "Unusual payroll feature combination",
                        "severity": "moderate",
                        "score": 45 if flagged else 37,
                        "amount": None,
                        "evidence": {
                            "message": "Available payroll features differ from the reference distribution. Review the underlying record.",
                            "model_version": MODEL_VERSION,
                            "mode": meta["mode"],
                            "isolation_score": round(float(isolation[index]), 4),
                            "percentile": round(float(scores[index] * 100), 2),
                            "lof_score": round(float(local_scores[index]), 4),
                            "features": [
                                {
                                    "name": str(names[i]),
                                    "actual": round(float(observed[index, i]), 6),
                                    "median": round(float(median[i]), 6),
                                    "q1": round(float(q1[i]), 6),
                                    "q3": round(float(q3[i]), 6),
                                    "robust_z": round(float(z[index, i]), 2),
                                }
                                for i in top
                                if not unavailable[index, i]
                            ],
                        },
                    },
                )
            )
    return events, meta


def review_records(
    records,
    rules,
    history,
    reference,
    sensitivity=1.0,
    use_models=True,
    evaluation=None,
    artifact=None,
    capture=False,
    risk=None,
):
    start = perf_counter()
    outcomes = defaultdict(Counter)
    events = []
    weights = {**RISK_POINTS, **(risk or {}).get("severity", {})}
    for record, context in zip(records, contexts(records, history)):
        evaluations = {}
        for rule in rules:
            if record["errors"] and rule["key"] != "duplicate-payment":
                outcomes[rule["key"]]["not_evaluated"] += 1
                evaluations[rule["key"]] = {
                    "outcome": "not_evaluated",
                    "version": rule["version"],
                    "missing": "valid_record",
                }
                continue
            result = evaluate(rule, context)
            evaluations[rule["key"]] = {**result, "version": rule["version"]}
            outcomes[rule["key"]][result["outcome"]] += 1
            if result["outcome"] != "failed":
                continue
            delta = result.get("difference")
            field = rule.get("financial_field")
            amount_ = amount(delta) if field and delta is not None else None
            if field == "pf_deduction" and amount_ is not None:
                amount_ = -amount_
            if (
                rule["key"] == "duplicate-payment"
                and context["duplicate_excess"]
                and Decimal(context.get("net_salary", "0")) > 0
            ):
                amount_ = amount(context["net_salary"])
                field = "duplicate_payment"
            events.append(
                (
                    record,
                    {
                        "title": rule["name"],
                        "kind": "rule",
                        "severity": rule["severity"],
                        "score": weights[rule["severity"]],
                        "amount": amount_,
                        "evidence": {
                            **result,
                            "rule_key": rule["key"],
                            "rule_version": rule["version"],
                            "source": rule["source"],
                            "formula": rule["expected"],
                            "condition": rule["condition"],
                            "message": rule["message"],
                            "suggestion": rule["suggestion"],
                            "financial_field": field,
                            "amount_quality": "estimated duplicate payment"
                            if field == "duplicate_payment"
                            else "calculated difference"
                            if field
                            else None,
                        },
                    },
                )
            )
        if capture:
            record["evaluations"] = evaluations
        if record["errors"]:
            events.append(
                (
                    record,
                    {
                        "title": "Payroll data validation",
                        "kind": "validation",
                        "severity": "high",
                        "score": 55,
                        "amount": None,
                        "evidence": {
                            "message": "The source row requires data cleanup.",
                            "errors": record["errors"],
                        },
                    },
                )
            )
    detected, metadata = (
        model_flags(records, history, reference, sensitivity, evaluation, artifact)
        if use_models
        else ([], {"mode": "disabled"})
    )
    events.extend(detected)
    grouped = defaultdict(list)
    for row, event in events:
        grouped[row["source_row"]].append(event)
    for related in grouped.values():
        base = max(item["score"] for item in related)
        count_bonus = min((len(related) - 1) * (risk or {}).get("per_signal", 4), 12)
        monetary_bonus = (
            (risk or {}).get("monetary_bonus", 5)
            if any(item["amount"] and abs(item["amount"]) >= 5000 for item in related)
            else 0
        )
        for event in related:
            event["evidence"]["priority"] = {
                "base": base,
                "related_signals": count_bonus,
                "financial_evidence": monetary_bonus,
            }
            event["score"] = min(100, base + count_bonus + monetary_bonus)
    metrics = summarize(records, events)
    return events, {
        **metrics,
        "outcomes": {key: dict(value) for key, value in outcomes.items()},
        "model": metadata,
        "processing_ms": round((perf_counter() - start) * 1000),
    }


def exposure(events):
    by_row = defaultdict(dict)
    for row, event in events:
        if event.get("status") in {"resolved", "dismissed"}:
            continue
        field = event["evidence"].get("financial_field")
        delta = event["amount"]
        if field and delta is not None:
            existing = by_row[row["source_row"]].get(field)
            if existing is None or abs(delta) > abs(existing):
                by_row[row["source_row"]][field] = delta
    return {
        row: values["duplicate_payment"]
        if "duplicate_payment" in values
        else values["net_salary"]
        if "net_salary" in values
        else (values["gross_salary"] if "gross_salary" in values else values.get("overtime_amount", Decimal(0)))
        + values.get("pf_deduction", Decimal(0))
        for row, values in by_row.items()
    }


def summarize(records, events):
    invalid = {row["source_row"] for row in records if row["errors"]}
    flagged = {row["source_row"] for row, _ in events}
    amounts = exposure(events)
    estimated = {
        row["source_row"]
        for row, item in events
        if item["evidence"].get("financial_field") == "duplicate_payment"
        and item.get("status") not in {"resolved", "dismissed"}
    }
    estimated_total = sum((amounts.get(row, Decimal(0)) for row in estimated), Decimal(0))
    rule_records = {row["source_row"] for row, event in events if event["kind"] == "rule"}
    model_records = {row["source_row"] for row, event in events if event["kind"] == "ml"}
    over = sum((x for x in amounts.values() if x > 0), Decimal(0))
    under = sum((-x for x in amounts.values() if x < 0), Decimal(0))
    counts = Counter(event["title"] for _, event in events)
    return {
        "total": len(records),
        "valid": len(records) - len(invalid),
        "invalid": len(invalid),
        "clean": len(records) - len(flagged | invalid),
        "flagged": len(flagged),
        "flagged_rate": round(100 * len(flagged) / max(len(records), 1), 2),
        "payroll": str(
            sum((Decimal(r["values"].get("net_salary", "0")) for r in records if not r["errors"]), Decimal(0))
        ),
        "events": len(events),
        "critical": sum(e["severity"] == "critical" for _, e in events),
        "severity": dict(Counter(e["severity"] for _, e in events)),
        "detectors": dict(Counter(e["kind"] for _, e in events)),
        "rule_counts": dict(counts),
        "detector_overlap": {
            "rule_only": len(rule_records - model_records),
            "ml_only": len(model_records - rule_records),
            "rule_and_ml": len(rule_records & model_records),
        },
        "departments": dict(
            Counter(
                {
                    department: len(
                        {
                            r["source_row"]
                            for r, _ in events
                            if r["values"].get("department", "Unassigned") == department
                        }
                    )
                    for department in {r["values"].get("department", "Unassigned") for r, _ in events}
                }
            )
        ),
        "most_common": counts.most_common(1)[0][0] if counts else None,
        "overpayments": str(over),
        "underpayments": str(under),
        "exposure": str(over + under),
        "duplicate_estimated": str(estimated_total),
        "calculated_exposure": str(over + under - estimated_total),
        "readiness": "Review required" if flagged or invalid else "Ready for review sign-off",
    }
