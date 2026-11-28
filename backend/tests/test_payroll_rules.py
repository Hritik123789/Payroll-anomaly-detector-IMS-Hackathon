import io
from collections import defaultdict
from decimal import Decimal

import pytest
from openpyxl import Workbook, load_workbook
from pydantic import ValidationError

from app.ai_api import RuleSketch
from app.demo_data import CURRENT_PERIOD, generate, month_offset
from app.detection import exposure, review_records
from app.evaluation import records
from app.governance_api import apply_adjustments
from app.payroll import amount, expected_gross, expected_net, normalize, read_workbook, suggest
from app.reports_api import csv_file, workbook_file
from app.rules import RuleDraft, catalog, contexts, evaluate, field, op, value
from app.runs import history_context


@pytest.mark.parametrize(
    ("raw", "expected"), [("₹1,23,456.555", "123456.56"), ("-1,200.005", "-1200.01"), ("0.10", "0.10")]
)
def test_decimal_money(raw, expected):
    assert amount(raw) == Decimal(expected)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "12,34", "=1+1", "1000000000000"])
def test_bad_numeric_values(value):
    with pytest.raises(ValueError):
        amount(value)


def test_mapping_blank_rows_and_period_validation():
    data = b"EmployeeCode,BasicPay,NetPay,Overtime,Month\nE1,1000,899,1,2026-11\n\nE1,abc,80,2,2026-10\n"
    sheet = read_workbook("payroll.csv", data)["CSV"]
    mapping = suggest(sheet["headers"])
    assert mapping["employee_id"] == "EmployeeCode"
    rows = normalize(sheet, mapping, CURRENT_PERIOD)
    assert not rows[0]["errors"]
    assert any(issue["message"] == "Blank row" for issue in rows[1]["errors"])
    assert {error["field"] for error in rows[2]["errors"]} == {"employee_id", "basic_salary", "payroll_period"}
    with pytest.raises(ValueError, match="Required"):
        normalize(sheet, {"net_salary": "NetPay"}, CURRENT_PERIOD)


def test_income_reconciliation_and_overlay():
    rows, _ = generate(count=10)
    data = rows[0]
    assert expected_gross(data) == data["gross_salary"]
    assert expected_net(data) == data["net_salary"]
    proposed = Decimal(data["pf_deduction"]) + Decimal("10.50")
    corrected = apply_adjustments(data, {"pf_deduction": proposed})
    assert Decimal(corrected["total_deductions"]) == data["total_deductions"] + Decimal("10.50")
    assert Decimal(corrected["net_salary"]) == data["net_salary"] - Decimal("10.50")
    assert data["pf_deduction"] != proposed


def test_workbook_formula_is_preserved_as_validation_issue():
    stream = io.BytesIO()
    book = Workbook()
    book.active.append(["Employee ID", "BasicPay", "NetPay"])
    book.active.append(["E1", "=1+1", 100])
    book.save(stream)
    sheet = read_workbook("Payroll.xlsx", stream.getvalue())[book.active.title]
    norm = normalize(sheet, suggest(sheet["headers"]), CURRENT_PERIOD)
    assert norm[0]["errors"][0]["message"] == "Spreadsheet formulas are not accepted"


@pytest.mark.parametrize(
    ("filename", "payload"),
    [("p.xlsx", b"wrong format"), ("p.csv", b"a\x00,b"), ("p.xlsm", b"PK"), ("p.xlsx", b"PKinvalid")],
)
def test_file_content_guard(filename, payload):
    with pytest.raises(ValueError):
        read_workbook(filename, payload)


def test_nested_conditions_missing_and_zero_division():
    draft = RuleDraft(
        name="Nested rule",
        condition=op(
            "and",
            op("eq", field("department"), value("Operations")),
            op("or", op("gt", field("overtime_hours"), value(80)), op("lt", field("leave_balance"), value(-2))),
        ),
    )
    context = {"payroll_period": CURRENT_PERIOD, "department": "Operations", "leave_balance": "-3"}
    assert evaluate(draft.model_dump(), context)["outcome"] == "failed"
    assert evaluate(draft.model_dump(), {**context, "department": "Finance"})["outcome"] == "passed"
    assert evaluate(draft.model_dump(), {**context, "leave_balance": "0"})["outcome"] == "not_evaluated"
    div = RuleDraft(name="Division guard", condition=op("gt", op("div", value(1), value(0)), value(20)))
    assert evaluate(div.model_dump(), context)["outcome"] == "evaluation_error"


@pytest.mark.parametrize(
    "expression",
    [{"op": "execute", "args": []}, {"field": "password_hash"}, {"op": "and", "args": [{"value": 1}]}],
)
def test_rule_validation_rejects_unsupported_nodes(expression):
    with pytest.raises(ValidationError):
        RuleDraft(name="Invalid rule", condition=expression)


def test_demo_rules_and_hybrid_against_separated_truth():
    clean, _ = records(month_offset(CURRENT_PERIOD, -1), 300, False)
    rows, truth = records(CURRENT_PERIOD, 300, True)
    rules = [{**item, "version": 1} for item in catalog()]
    alternatives = defaultdict(set)
    events, summary = review_records(rows, rules, history_context(clean), clean, evaluation=alternatives)
    triggered = {item["evidence"].get("rule_key") for _, item in events if item["kind"] == "rule"}
    assert triggered == {item["key"] for item in rules}
    assert summary["flagged"] == len({item["source_row"] for item in truth})
    assert summary["total"] == summary["valid"] + summary["invalid"] == 300
    assert summary["model"]["isolation_forest"] and summary["model"]["local_outlier_factor"]
    rule_ids = {r["source_row"] for r, e in events if e["kind"] in {"rule", "validation"}}
    assert {r["source_row"] for r, e in events if e["kind"] in {"ml", "statistical"}} - rule_ids
    assert not any("employee" in feature.casefold() for feature in summary["model"]["features"])
    assert set(alternatives["Isolation Forest"]) and set(alternatives["Local Outlier Factor"])


def test_historical_rule_unavailable_without_reference():
    rows, _ = records(CURRENT_PERIOD, 30, False)
    historical = next(rule for rule in catalog() if rule["key"] == "salary-increase")
    result = evaluate(historical, contexts(rows, {})[0])
    assert result["outcome"] == "not_evaluated"


def test_compact_model_sketch_builds_valid_compound_rule():
    sketch = RuleSketch.model_validate(
        {
            "name": "Review overtime and payment share",
            "severity": "high",
            "clauses": [
                {"field": "overtime_hours", "operator": "gt", "threshold": 60},
                {
                    "field": "overtime_amount",
                    "operator": "gt",
                    "compare_to_field": "basic_salary",
                    "multiplier": 0.2,
                },
            ],
        }
    )
    rule = sketch.definition().model_dump()
    assert rule["condition"]["op"] == "and"
    assert (
        evaluate(
            rule,
            {
                "payroll_period": CURRENT_PERIOD,
                "overtime_hours": "65",
                "overtime_amount": "13000",
                "basic_salary": "60000",
            },
        )["outcome"]
        == "failed"
    )
    assert (
        evaluate(
            rule,
            {
                "payroll_period": CURRENT_PERIOD,
                "overtime_hours": "65",
                "overtime_amount": "11500",
                "basic_salary": "60000",
            },
        )["outcome"]
        == "passed"
    )


def test_exposure_deduplicates_record_and_components():
    row = {"source_row": 2}

    def event(field_name, delta, status="open"):
        return {"amount": Decimal(delta), "status": status, "evidence": {"financial_field": field_name}}

    evidence = [
        (row, event("net_salary", "100.50")),
        (row, event("net_salary", "90")),
        (row, event("gross_salary", "100")),
        (row, event("overtime_amount", "90")),
        (row, event("net_salary", "500", "resolved")),
    ]
    assert exposure(evidence) == {2: Decimal("100.50")}


def test_spreadsheet_export_treats_untrusted_text_as_text():
    grid = [["Employee", "Net"], ["=PAYGUARD_TEST", Decimal("-120.50")]]
    book = load_workbook(io.BytesIO(workbook_file({"Payroll": grid})))
    assert book.active["A2"].data_type == "s"
    assert book.active["A2"].value == "'=PAYGUARD_TEST"
    assert book.active["B2"].value == -120.5
    assert "'=PAYGUARD_TEST" in csv_file(grid).decode("utf-8-sig")
