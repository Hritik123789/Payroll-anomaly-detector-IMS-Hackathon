import csv
import io
import re
import zipfile
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import PurePath

from openpyxl import load_workbook

from .config import MAX_ROWS

IDENTITY = (
    "employee_id",
    "employee_name",
    "department",
    "designation",
    "employment_type",
    "joining_date",
    "exit_date",
    "payroll_period",
    "payment_reference",
    "payment_status",
)
EARNINGS = (
    "basic_salary",
    "hra",
    "dearness_allowance",
    "special_allowance",
    "other_allowances",
    "bonus",
    "incentives",
    "overtime_amount",
)
DEDUCTIONS = (
    "pf_deduction",
    "esi_deduction",
    "professional_tax",
    "tds",
    "loan_deduction",
    "leave_deduction",
    "other_deductions",
)
MONEY = (*EARNINGS, *DEDUCTIONS, "overtime_rate", "gross_salary", "total_deductions", "net_salary")
NUMERIC = (*MONEY, "overtime_hours", "working_days", "days_present", "paid_leave", "unpaid_leave", "leave_balance")
FIELDS = (*IDENTITY, *NUMERIC)
REQUIRED = ("employee_id", "basic_salary", "net_salary")
ALIASES = {
    "employee_id": ["EmployeeCode", "EmpID", "Staff ID", "Employee Number", "Employee"],
    "employee_name": ["Name", "Employee Full Name", "Staff Name"],
    "department": ["Dept", "Business Unit", "Division"],
    "designation": ["Role", "Title", "Job Title"],
    "payroll_period": ["Month", "Period", "Payroll Month"],
    "basic_salary": ["BasicPay", "Basic", "Base Salary"],
    "gross_salary": ["GrossPay", "Gross", "Total Earnings"],
    "net_salary": ["NetPay", "Take Home Pay", "Net"],
    "overtime_hours": ["Overtime", "OT Hours"],
    "overtime_rate": ["OT Rate", "Overtime Hourly Rate"],
    "overtime_amount": ["OT Amount", "Overtime Pay"],
    "leave_balance": ["Leave", "Remaining Leave"],
    "pf_deduction": ["PF", "Provident Fund", "EPF"],
    "total_deductions": ["Deductions", "Total Deduction"],
    "payment_reference": ["Payment ID", "Transaction Reference", "Reference"],
    "other_allowances": ["Allowances", "Allowance"],
}
PERIOD = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
CENTS = Decimal("0.01")
MISSING = "__payguard_formula__"


def amount(value: object) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError("Expected a finite number")
    raw = str(value).strip().replace("₹", "").strip()
    if "," in raw and not re.fullmatch(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d+)?", raw):
        raise ValueError("Invalid thousands grouping")
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,2})?", raw.replace(",", "")):
        raise ValueError("Expected a finite number")
    try:
        number = Decimal(raw.replace(",", ""))
        if not number.is_finite() or abs(number) > Decimal("999999999999"):
            raise ValueError("Number outside supported range")
        return number.quantize(CENTS, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("Expected a finite number") from exc


def clean_filename(name: str) -> str:
    basename = PurePath(name.replace("\\", "/")).name
    return "".join(ch for ch in basename if ch.isprintable())[:255]


def _cells(row):
    result = []
    for cell in row:
        value = cell.value
        if cell.data_type == "f":
            value = MISSING
        elif isinstance(value, (date, datetime)):
            value = value.date().isoformat() if isinstance(value, datetime) else value.isoformat()
        result.append(None if value is None else str(value))
    return result


def _sheet(rows) -> dict:
    iterator = iter(rows)
    try:
        headers = [str(value or "").strip() for value in next(iterator)]
    except StopIteration as exc:
        raise ValueError("The worksheet is empty") from exc
    while headers and not headers[-1]:
        headers.pop()
    if not headers or len(headers) > 120 or any(not h or len(h) > 120 or h == MISSING for h in headers):
        raise ValueError("Provide 1–120 named columns with a header in the first row")
    if len(set(h.casefold() for h in headers)) != len(headers):
        raise ValueError("Column headers must be unique")
    records = []
    for index, row in enumerate(iterator):
        if index >= MAX_ROWS:
            raise ValueError(f"A worksheet may contain at most {MAX_ROWS:,} records")
        if any(value not in (None, "") for value in row[len(headers) :]):
            raise ValueError(f"Row {index + 2} has values outside the header")
        if any(value is not None and len(str(value)) > 2000 for value in row):
            raise ValueError(f"Row {index + 2} contains a cell larger than 2,000 characters")
        records.append((list(row) + [None] * len(headers))[: len(headers)])
    if not records:
        raise ValueError("Include at least one payroll row")
    return {"headers": headers, "rows": records}


def read_workbook(filename: str, content: bytes) -> dict:
    suffix = PurePath(filename).suffix.lower()
    if suffix == ".csv":
        if b"\x00" in content or content.startswith(b"PK"):
            raise ValueError("Expected a UTF-8 CSV file")
        try:
            source = io.StringIO(content.decode("utf-8-sig"), newline="")
            return {"CSV": _sheet(csv.reader(source, strict=True))}
        except (UnicodeDecodeError, csv.Error) as exc:
            raise ValueError("Expected a valid UTF-8 CSV file") from exc
    if suffix != ".xlsx" or not content.startswith(b"PK"):
        raise ValueError("Choose a CSV or XLSX payroll file")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            items = archive.infolist()
            if len(items) > 500 or sum(item.file_size for item in items) > 48 * 1024 * 1024:
                raise ValueError("Workbook expands beyond supported limits")
            if any("vbaproject" in item.filename.casefold() for item in items):
                raise ValueError("Macro-enabled workbooks are unavailable")
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            if len(workbook.worksheets) > 12:
                raise ValueError("A workbook may contain at most 12 worksheets")
            result = {}
            rejected = []
            for sheet in workbook.worksheets:
                if (sheet.max_column or 0) > 120 or (sheet.max_row or 0) > MAX_ROWS + 1:
                    rejected.append(sheet.title)
                    continue
                try:
                    result[sheet.title] = _sheet(_cells(row) for row in sheet.iter_rows(max_col=120))
                except ValueError:
                    rejected.append(sheet.title)
            if not result:
                raise ValueError("No worksheet has a valid header and payroll rows")
            return result
        finally:
            workbook.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("The XLSX workbook could not be opened") from exc


def suggest(headers: list[str], aliases: dict | None = None) -> dict[str, str]:
    def normalize(value: str) -> str:
        return re.sub(r"[^a-z0-9]", "", value.casefold())

    lookup = {normalize(h): h for h in reversed(headers)}
    result = {}
    used = set()
    for field in FIELDS:
        candidates = [field, *ALIASES.get(field, []), *(aliases or {}).get(field, [])]
        for name in candidates:
            if (match := lookup.get(normalize(name))) and match not in used:
                result[field] = match
                used.add(match)
                break
    return result


def preview(sheet: dict, aliases: dict | None = None) -> dict:
    headers, rows = sheet["headers"], sheet["rows"]
    columns = []
    for index, header in enumerate(headers):
        values = [row[index] for row in rows if row[index] not in (None, "")]
        detected = "empty"
        if values:
            try:
                for value in values[:30]:
                    amount(value)
                detected = "number"
            except ValueError:
                detected = "text"
        columns.append({"name": header, "type": detected, "missing": len(rows) - len(values)})
    return {
        "headers": headers,
        "rows": rows[:6],
        "columns": columns,
        "total": len(rows),
        "suggested_mapping": suggest(headers, aliases),
    }


def normalize(sheet: dict, mapping: dict[str, str], period: str) -> list[dict]:
    if not PERIOD.fullmatch(period):
        raise ValueError("Use a payroll period in YYYY-MM format")
    if set(mapping) - set(FIELDS) or set(mapping.values()) - set(sheet["headers"]):
        raise ValueError("Mapping contains an unknown payroll field or source column")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("A source column may map to only one payroll field")
    missing = set(REQUIRED) - set(mapping)
    if missing:
        raise ValueError("Required mappings: " + ", ".join(sorted(missing)))
    mapped = {field: sheet["headers"].index(column) for field, column in mapping.items()}
    records = []
    observed = set()
    for index, row in enumerate(sheet["rows"], 2):
        errors = []
        values = {}
        if all(value is None or not str(value).strip() for value in row):
            errors.append({"field": "row", "message": "Blank row"})
        for field, position in mapped.items():
            raw = str(row[position] if row[position] is not None else "").strip()
            if raw == MISSING:
                errors.append({"field": field, "message": "Spreadsheet formulas are not accepted"})
            elif not raw:
                if field in REQUIRED:
                    errors.append({"field": field, "message": "Required value is missing"})
            elif field in NUMERIC:
                try:
                    values[field] = str(amount(raw))
                except ValueError as exc:
                    errors.append({"field": field, "message": str(exc)})
            elif field in {"joining_date", "exit_date"}:
                try:
                    values[field] = date.fromisoformat(raw).isoformat()
                except ValueError:
                    errors.append({"field": field, "message": "Expected an ISO date (YYYY-MM-DD)"})
            elif field == "payroll_period":
                try:
                    actual = raw if PERIOD.fullmatch(raw) else date.fromisoformat(raw).isoformat()[:7]
                    if actual != period:
                        errors.append({"field": field, "message": "Period differs from the selected period"})
                except ValueError:
                    errors.append({"field": field, "message": "Expected a payroll period or an ISO date"})
            elif len(raw) > 120:
                errors.append({"field": field, "message": "Value exceeds 120 characters"})
            else:
                values[field] = raw
        values["payroll_period"] = period
        employee_id = values.get("employee_id", "")
        if employee_id and employee_id in observed:
            errors.append({"field": "employee_id", "message": "Duplicate employee-period record"})
        if employee_id:
            observed.add(employee_id)
        records.append({"source_row": index, "values": values, "errors": errors})
    return records


def expected_gross(values: dict) -> Decimal | None:
    if "basic_salary" not in values or not any(field in values for field in EARNINGS[1:]):
        return None
    return sum((Decimal(values.get(field, "0")) for field in EARNINGS), Decimal(0))


def expected_net(values: dict) -> Decimal | None:
    if "gross_salary" not in values or "total_deductions" not in values:
        return None
    return Decimal(values["gross_salary"]) - Decimal(values["total_deductions"])
