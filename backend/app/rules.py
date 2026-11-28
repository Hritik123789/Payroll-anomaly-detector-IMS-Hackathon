from collections import Counter, defaultdict
from decimal import Decimal, DecimalException
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .payroll import EARNINGS, FIELDS, NUMERIC, amount

SEVERITIES = ("low", "moderate", "high", "critical")
VIRTUAL = (
    "duplicate_employee",
    "duplicate_payment",
    "previous_basic_salary",
    "gross_expected",
    "net_expected",
    "department_average_basic",
    "role_average_basic",
)
BINARY = {"eq", "ne", "gt", "gte", "lt", "lte", "contains", "in", "add", "sub", "mul", "div", "absdiff"}
UNARY = {"empty", "not_empty", "not", "abs"}
OPERATORS = BINARY | UNARY | {"between", "and", "or"}
PREDICATES = {
    "eq",
    "ne",
    "gt",
    "gte",
    "lt",
    "lte",
    "contains",
    "in",
    "empty",
    "not_empty",
    "between",
    "and",
    "or",
    "not",
}


def validate_expression(node: dict, depth: int = 0, count: list[int] | None = None) -> dict:
    if count is None:
        count = [0]
    count[0] += 1
    if not isinstance(node, dict) or depth > 8 or count[0] > 90:
        raise ValueError("Rule exceeds the expression size or nesting limit")
    if set(node) == {"field"}:
        if not isinstance(node["field"], str) or node["field"] not in (*FIELDS, *VIRTUAL):
            raise ValueError("Unknown payroll field")
        return node
    if set(node) == {"value"}:
        v = node["value"]
        if isinstance(v, (str, bool, int, float)) or v is None:
            if len(str(v)) <= 120:
                return node
        if (
            isinstance(v, list)
            and len(v) <= 30
            and all(isinstance(x, (str, int, float, bool)) and len(str(x)) <= 120 for x in v)
        ):
            return node
        raise ValueError("Unsupported literal")
    op, args = node.get("op"), node.get("args")
    if set(node) != {"op", "args"} or not isinstance(op, str) or op not in OPERATORS or not isinstance(args, list):
        raise ValueError("Unknown rule operation")
    expected = 2 if op in BINARY else 1 if op in UNARY else 3
    if (op in {"and", "or"} and not 2 <= len(args) <= 12) or (op not in {"and", "or"} and len(args) != expected):
        raise ValueError(f"Invalid operand count for {op}")
    for child in args:
        validate_expression(child, depth + 1, count)
    if op in {"and", "or", "not"} and any(c.get("op") not in PREDICATES for c in args):
        raise ValueError("Boolean groups require conditions")
    return node


class RuleDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=3, max_length=150)
    description: str = Field(default="", max_length=600)
    category: str = Field(default="Custom", max_length=70)
    severity: Literal["low", "moderate", "high", "critical"] = "high"
    condition: dict
    applicability: dict | None = None
    actual: dict | None = None
    expected: dict | None = None
    message: str = Field(default="", max_length=500)
    suggestion: str = Field(default="", max_length=500)
    financial_field: str | None = None
    effective: str | None = Field(default=None, pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")
    expires: str | None = Field(default=None, pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")

    @field_validator("condition", "applicability", "actual", "expected")
    @classmethod
    def expression(cls, value: dict | None) -> dict | None:
        return validate_expression(value) if value is not None else None

    @model_validator(mode="after")
    def check_consistency(self):
        if self.condition.get("op") not in PREDICATES or (
            self.applicability and self.applicability.get("op") not in PREDICATES
        ):
            raise ValueError("Rule and applicability expressions must produce a condition")
        if self.financial_field and self.financial_field not in {
            "net_salary",
            "gross_salary",
            "pf_deduction",
            "overtime_amount",
        }:
            raise ValueError("Financial field is not supported")
        if self.expires and self.effective and self.expires < self.effective:
            raise ValueError("Expiry precedes the effective period")
        return self


class MissingData(Exception):
    pass


def operand(node: dict, context: dict) -> Any:
    if "field" in node:
        value = context.get(node["field"])
        if value is None or value == "":
            raise MissingData(node["field"])
        return Decimal(value) if node["field"] in NUMERIC or node["field"] in VIRTUAL[2:] else value
    if "value" in node:
        val = node["value"]
        return Decimal(str(val)) if type(val) in (int, float) else val
    op, nodes = node["op"], node["args"]
    if op in {"empty", "not_empty"}:
        try:
            value = operand(nodes[0], context)
        except MissingData:
            value = None
        is_empty = value is None or value == ""
        return is_empty if op == "empty" else not is_empty
    if op in {"and", "or"}:
        missing = None
        for child in nodes:
            try:
                if bool(operand(child, context)) == (op == "or"):
                    return op == "or"
            except MissingData as exc:
                missing = exc
        if missing:
            raise missing
        return op == "and"
    args = [operand(child, context) for child in nodes]
    a, *tail = args
    b = tail[0] if tail else None
    if isinstance(a, Decimal) and isinstance(b, str) and op not in {"contains", "in"}:
        b = Decimal(b)
    if isinstance(b, Decimal) and isinstance(a, str):
        a = Decimal(a)
    if op == "eq":
        return a == b
    if op == "ne":
        return a != b
    if op == "gt":
        return a > b
    if op == "gte":
        return a >= b
    if op == "lt":
        return a < b
    if op == "lte":
        return a <= b
    if op == "between":
        return b <= a <= (Decimal(tail[1]) if isinstance(a, Decimal) else tail[1])
    if op == "contains":
        return str(b).casefold() in str(a).casefold()
    if op == "in":
        if not isinstance(b, list):
            raise ValueError("List comparison requires a list")
        return a in b
    if op == "add":
        return Decimal(a) + Decimal(b)
    if op == "sub":
        return Decimal(a) - Decimal(b)
    if op == "mul":
        return Decimal(a) * Decimal(b)
    if op == "div":
        return Decimal(a) / Decimal(b)
    if op == "absdiff":
        return abs(Decimal(a) - Decimal(b))
    if op == "abs":
        return abs(Decimal(a))
    if op == "not":
        return not a
    raise ValueError("Unsupported operator")


def evaluate(rule: dict, context: dict) -> dict:
    period = context["payroll_period"]
    if (rule.get("effective") and period < rule["effective"]) or (
        rule.get("expires") and period > rule["expires"]
    ):
        return {"outcome": "not_applicable"}
    try:
        if rule.get("applicability") and not operand(rule["applicability"], context):
            return {"outcome": "not_applicable"}
        if not operand(rule["condition"], context):
            return {"outcome": "passed"}
    except MissingData as exc:
        return {"outcome": "not_evaluated", "missing": str(exc)}
    except (DecimalException, TypeError, ValueError, OverflowError):
        return {"outcome": "evaluation_error", "message": "Operands are incompatible or the divisor is zero"}
    evidence = {}
    for key in ("actual", "expected"):
        expression = rule.get(key)
        if expression:
            try:
                value = operand(expression, context)
                evidence[key] = str(amount(value)) if isinstance(value, Decimal) else value
            except (DecimalException, MissingData, TypeError, ValueError, OverflowError):
                evidence[key] = None
    actual, expected = evidence.get("actual"), evidence.get("expected")
    try:
        evidence["difference"] = str(amount(actual) - amount(expected))
    except ValueError:
        evidence["difference"] = None
    return {"outcome": "failed", **evidence}


def field(name):
    return {"field": name}


def value(literal):
    return {"value": literal}


def op(name, *args):
    return {"op": name, "args": list(args)}


def catalog() -> list[dict]:
    def build(
        key,
        name,
        source,
        category,
        severity,
        operator,
        actual,
        expected,
        message,
        financial=None,
        reconcile=False,
        applicability=None,
        suggestion="Verify source payroll data.",
    ):
        condition = (
            op("gt", op("absdiff", actual, expected), value("0.05"))
            if reconcile
            else op(operator, actual, expected)
        )
        definition = RuleDraft(
            name=name,
            description=message,
            category=category,
            severity=severity,
            condition=condition,
            actual=actual,
            expected=expected,
            financial_field=financial,
            message=message,
            suggestion=suggestion,
            applicability=applicability,
        ).model_dump()
        return {"key": key, "source": source, **definition}

    ims, provisional, original = "IMS confirmed", "Provisional starter", "PayGuard original"
    return [
        build(
            "negative-net",
            "Negative net pay",
            ims,
            "Net pay",
            "critical",
            "lt",
            field("net_salary"),
            value(0),
            "Net pay falls below zero.",
            suggestion="Review deductions and reconcile net pay.",
        ),
        build(
            "overtime-limit",
            "Monthly overtime limit",
            ims,
            "Overtime",
            "high",
            "gt",
            field("overtime_hours"),
            value(80),
            "Monthly overtime exceeds the configured threshold.",
            suggestion="Confirm approved timesheets.",
        ),
        build(
            "leave-floor",
            "Leave balance below minimum",
            ims,
            "Attendance",
            "moderate",
            "lt",
            field("leave_balance"),
            value(-2),
            "Leave balance falls below the configured limit.",
        ),
        build(
            "pf-rate",
            "PF deduction mismatch",
            ims,
            "Deductions",
            "high",
            "gt",
            field("pf_deduction"),
            op("mul", field("basic_salary"), value("0.12")),
            "PF differs from the demonstration rate on basic pay.",
            "pf_deduction",
            True,
            suggestion="Recalculate PF using the configured demonstration policy.",
        ),
        build(
            "gross-reconcile",
            "Gross salary reconciliation",
            provisional,
            "Reconciliation",
            "high",
            "gt",
            field("gross_salary"),
            field("gross_expected"),
            "Gross salary differs from the sum of available mapped earnings.",
            "gross_salary",
            True,
        ),
        build(
            "net-reconcile",
            "Net salary reconciliation",
            provisional,
            "Reconciliation",
            "high",
            "gt",
            field("net_salary"),
            field("net_expected"),
            "Net salary differs from gross salary less total deductions.",
            "net_salary",
            True,
        ),
        {
            **build(
                "duplicate-payment",
                "Duplicate payroll or payment reference",
                original,
                "Payments",
                "critical",
                "eq",
                field("duplicate_payment"),
                value(True),
                "The employee or payment reference occurs more than once.",
                suggestion="Verify duplicate payment references before releasing payroll.",
            ),
            "condition": op(
                "or",
                op("eq", field("duplicate_employee"), value(True)),
                op("eq", field("duplicate_payment"), value(True)),
            ),
            "actual": op(
                "or",
                op("eq", field("duplicate_employee"), value(True)),
                op("eq", field("duplicate_payment"), value(True)),
            ),
        },
        build(
            "overtime-reconcile",
            "Overtime payment mismatch",
            original,
            "Overtime",
            "high",
            "gt",
            field("overtime_amount"),
            op("mul", field("overtime_hours"), field("overtime_rate")),
            "Overtime amount differs from hours multiplied by the hourly rate.",
            "overtime_amount",
            True,
        ),
        build(
            "deduction-share",
            "Deduction share above threshold",
            original,
            "Deductions",
            "high",
            "gt",
            field("total_deductions"),
            op("mul", field("gross_salary"), value("0.45")),
            "Total deductions exceed the configured share of gross salary.",
            applicability=op("gt", field("gross_salary"), value(0)),
        ),
        build(
            "salary-increase",
            "Historical basic salary increase",
            original,
            "Historical",
            "moderate",
            "gt",
            field("basic_salary"),
            op("mul", field("previous_basic_salary"), value("1.20")),
            "Basic salary exceeds the previous period by the configured increase threshold.",
        ),
    ]


def contexts(records: list[dict], historical: dict[str, dict]) -> list[dict]:
    employees = Counter(row["values"].get("employee_id") for row in records)
    payments = Counter(row["values"].get("payment_reference") for row in records)
    departments = defaultdict(list)
    roles = defaultdict(list)
    for row in records:
        values = row["values"]
        if row["errors"] or "basic_salary" not in values:
            continue
        if values.get("department"):
            departments[values["department"]].append(Decimal(values["basic_salary"]))
        if values.get("designation"):
            roles[(values.get("department"), values["designation"])].append(Decimal(values["basic_salary"]))
    dep_average = {key: sum(items) / len(items) for key, items in departments.items() if len(items) >= 8}
    role_average = {key: sum(items) / len(items) for key, items in roles.items() if len(items) >= 8}
    seen_payments = set()
    results = []
    for row in records:
        values = row["values"]
        employee = values.get("employee_id")
        payment = values.get("payment_reference")
        available = [values[k] for k in EARNINGS[1:] if k in values]
        gross = (
            sum((Decimal(values.get(k, "0")) for k in EARNINGS), Decimal(0))
            if available and "basic_salary" in values
            else None
        )
        net = (
            Decimal(values["gross_salary"]) - Decimal(values["total_deductions"])
            if {"gross_salary", "total_deductions"} <= values.keys()
            else None
        )
        duplicate_excess = bool(payment and payment in seen_payments and not row["errors"])
        if payment and not row["errors"]:
            seen_payments.add(payment)
        results.append(
            {
                **values,
                "duplicate_employee": bool(employee and employees[employee] > 1),
                "duplicate_payment": bool(payment and payments[payment] > 1),
                "previous_basic_salary": historical.get(employee, {}).get("basic_salary"),
                "gross_expected": gross,
                "net_expected": net,
                "department_average_basic": dep_average.get(values.get("department")),
                "role_average_basic": role_average.get((values.get("department"), values.get("designation"))),
                "duplicate_excess": duplicate_excess,
            }
        )
    return results
