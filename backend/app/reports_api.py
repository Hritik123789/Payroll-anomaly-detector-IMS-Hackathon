import csv
import io
from collections import defaultdict
from decimal import Decimal
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select

from .analytics_api import department_values, latest_runs
from .config import DEMO_MODE, ROOT
from .demo_data import CURRENT_PERIOD, generate
from .governance_api import apply_adjustments
from .models import Audit, Correction, Organization, Run, Scenario, now
from .payroll import FIELDS, NUMERIC
from .runs import live_summary
from .security import DB, GOVERN, Actor, audit, notice, owned, permit

router = APIRouter(tags=["Reports"])

EXTRA_REPORTS = {
    "departments.xlsx",
    "employees.xlsx",
    "compliance.xlsx",
    "simulation.xlsx",
    "model.json",
    "historical.xlsx",
    "corrections.xlsx",
    "audit.xlsx",
}


def safe_cell(value):
    if isinstance(value, str) and (
        value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))
    ):
        return "'" + value
    return value


def csv_file(rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerows([[safe_cell(v) for v in row] for row in rows])
    return output.getvalue().encode("utf-8-sig")


def workbook_file(sheets):
    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append([safe_cell(v) for v in row])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        severity_fills = {"critical": "FCE0E4", "high": "FFF0D3", "moderate": "E6EFFF", "low": "E1F5ED"}
        labels = {cell.column: str(cell.value or "") for cell in sheet[1]}
        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor="12233E")
            cell.font = Font(bold=True, color="FFFFFF")
            sheet.column_dimensions[cell.column_letter].width = 25 if len(str(cell.value or "")) <= 25 else 40
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                label = labels[cell.column]
                if label == "Severity" and cell.value in severity_fills:
                    cell.fill = PatternFill("solid", fgColor=severity_fills[cell.value])
                if (
                    cell.data_type == "n"
                    and cell.value is not None
                    and (
                        "(" in label
                        or label in NUMERIC
                        or label in {"Original", "Proposed", "Net payroll", "Exposure"}
                    )
                ):
                    cell.number_format = "#,##0.00"
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()


def pdf_file(title, subtitle, summary, items, currency):
    stream = io.BytesIO()
    doc = SimpleDocTemplate(stream, title=title, author="PayGuard AI", leftMargin=42, rightMargin=42)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("PAYGUARD AI  /  ASSURANCE REPORT", styles["Heading3"]),
        Paragraph(escape(title), styles["Title"]),
        Paragraph(escape(subtitle), styles["Normal"]),
        Spacer(1, 18),
    ]
    table_rows = [["Payroll measure", "Result"], *[[str(k), str(v)] for k, v in summary]]
    table = Table(table_rows, colWidths=[256, 230], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#12233E")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F2F6FC"), colors.white]),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.extend([table, Spacer(1, 16), Paragraph("Highest-priority findings", styles["Heading2"])])
    for finding in items[:15]:
        line = f"{finding.employee_id or 'Source row'} | {finding.title} | {finding.severity.title()}"
        if finding.amount is not None:
            line += f" | {currency} {finding.amount:,.2f}"
        story.append(Paragraph(escape(line), styles["BodyText"]))
    story.extend(
        [
            Spacer(1, 14),
            Paragraph(
                "Amounts are potential discrepancies under the configured demonstration rules. "
                "Review the evidence before authorizing any adjustment. Payroll source records remain unchanged.",
                styles["Normal"],
            ),
        ]
    )
    doc.build(story)
    return stream.getvalue()


def download(payload, filename, content_type):
    return Response(
        payload, media_type=content_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.get("/demo/sample")
def sample(user: Actor, period: str = CURRENT_PERIOD):
    if not DEMO_MODE:
        raise HTTPException(404, "Demo data is disabled")
    rows, _ = generate(period, planted=True)
    from .demo_data import COLUMNS

    sheet = [COLUMNS, *[[row.get(field, "") for field in COLUMNS] for row in rows]]
    return download(
        csv_file([[Decimal(v) if isinstance(v, Decimal) else v for v in row] for row in sheet]),
        f"fictional-payroll-{period}.csv",
        "text/csv",
    )


@router.post("/reports/{run_id}/{report}")
def report(run_id: str, report: str, request: Request, user: Actor, db: DB):
    run = owned(db, Run, user, run_id)
    if run.status != "completed":
        raise HTTPException(409, "Select a completed payroll run")
    if (
        report
        not in {
            "anomalies.xlsx",
            "anomalies.csv",
            "corrected.xlsx",
            "executive.pdf",
            "validation.csv",
            "financial.xlsx",
        }
        | EXTRA_REPORTS
    ):
        raise HTTPException(404, "Report format is unavailable")
    if report == "audit.xlsx":
        permit(user, GOVERN | {"auditor"})
    if report == "simulation.xlsx":
        permit(user, GOVERN)
    metrics, rows, items, by_row = live_summary(db, run)
    organization = db.get(Organization, user.org_id)
    currency = organization.settings.get("currency", "INR")
    summary = [
        ("Organization", organization.name),
        ("Period", run.period),
        ("Generated (UTC)", now()),
        ("Total records", metrics["total"]),
        ("Valid records", metrics["valid"]),
        ("Invalid records", metrics["invalid"]),
        ("Flagged records", metrics["flagged"]),
        ("Critical findings", metrics["critical"]),
        ("Recorded net payroll", f"{currency} {metrics['payroll']}"),
        ("Potential overpayments", f"{currency} {metrics['overpayments']}"),
        ("Potential underpayments", f"{currency} {metrics['underpayments']}"),
        ("Unresolved exposure", f"{currency} {metrics['exposure']}"),
        ("Approved corrections", metrics["verified_corrections"]),
        ("Estimated duplicate exposure", f"{currency} {metrics['duplicate_estimated']}"),
    ]
    item_order = sorted(items, key=lambda item: (-item.score, item.employee_id))
    findings = [
        [
            "Employee ID",
            "Department",
            "Finding",
            "Detector",
            "Severity",
            "Priority",
            "Actual",
            "Expected",
            "Difference",
            f"Potential difference ({currency})",
            "Rule version",
            "Explanation",
            "Status",
        ]
    ]
    for item in item_order:
        e = item.evidence
        findings.append(
            [
                item.employee_id,
                item.department,
                item.title,
                item.kind,
                item.severity,
                item.score,
                e.get("actual"),
                e.get("expected"),
                e.get("difference"),
                item.amount,
                e.get("rule_version"),
                e.get("message"),
                item.status,
            ]
        )
    validation = [
        ["Source row", "Field", "Issue"],
        *[[row["source_row"], issue["field"], issue["message"]] for row in rows for issue in row["errors"]],
    ]
    if report == "executive.pdf":
        output = pdf_file(
            f"Payroll audit | {run.period}", f"{organization.name} | {run.name}", summary, item_order, currency
        )
        mime = "application/pdf"
    elif report == "model.json":
        evidence = ROOT / "data" / "evaluation.json"
        if not DEMO_MODE or not evidence.is_file():
            raise HTTPException(404, "Fictional model evaluation is unavailable")
        output = evidence.read_bytes()
        mime = "application/json"
    elif report.endswith(".csv"):
        output = csv_file(validation if report == "validation.csv" else findings)
        mime = "text/csv"
    else:
        sheets = {
            "Summary": [["Measure", "Result"], *summary],
            "Findings": findings,
            "Validation": validation,
            "Rule frequency": [["Rule or finding", "Count"], *metrics["rule_counts"].items()],
        }
        if report == "financial.xlsx":
            sheets["Deduplicated exposure"] = [
                ["Source row", f"Signed difference ({currency})"],
                *sorted(by_row.items()),
            ]
        if report == "departments.xlsx":
            sheets["Department summary"] = [
                ["Department", "Records", "Flagged", "Rate (%)", "Net payroll", "Exposure"]
            ]
            for row in department_values(rows, items, by_row):
                sheets["Department summary"].append(
                    [
                        row["name"],
                        row["records"],
                        row["flagged"],
                        row["rate"],
                        Decimal(row["payroll"]),
                        Decimal(row["exposure"]),
                    ]
                )
        if report == "compliance.xlsx":
            statuses = ("passed", "failed", "not_evaluated", "not_applicable", "evaluation_error")
            sheets["Rule outcomes"] = [
                ["Rule", "Version", *statuses],
                *[
                    [
                        rule["name"],
                        rule["version"],
                        *[
                            run.metrics.get("outcomes", {}).get(rule["key"], {}).get(status, 0)
                            for status in statuses
                        ],
                    ]
                    for rule in run.rules
                ],
            ]
        if report == "simulation.xlsx":
            scenarios = db.scalars(
                select(Scenario).where(
                    Scenario.org_id == user.org_id, Scenario.run_id == run.id, Scenario.name != ""
                )
            )
            fields = ("baseline", "proposed", "newly_flagged", "no_longer_flagged", "not_evaluated")
            sheets["Saved scenarios"] = [
                ["Scenario", *fields],
                *[[row.name, *[row.result.get(key) for key in fields]] for row in scenarios],
            ]
        if report == "historical.xlsx":
            sheets["Period history"] = [
                ["Period", "Net payroll", "Flagged records", "Invalid records", "Exposure"],
                *[
                    [
                        r.period,
                        Decimal(r.metrics.get("payroll", "0")),
                        r.metrics.get("flagged"),
                        r.metrics.get("invalid"),
                        Decimal(r.metrics.get("exposure", "0")),
                    ]
                    for r in latest_runs(db, user.org_id)
                    if r.period <= run.period
                ],
            ]
        if report == "audit.xlsx":
            events = db.scalars(
                select(Audit)
                .where(Audit.org_id == user.org_id, Audit.resource_id == run.id)
                .order_by(Audit.created_at)
            )
            sheets["Run audit trail"] = [
                ["Timestamp (UTC)", "Action", "Actor ID", "Resource", "Request ID"],
                *[[row.created_at, row.action, row.actor, row.resource, row.request_id] for row in events],
            ]
        if report in {"corrected.xlsx", "corrections.xlsx"}:
            changes = defaultdict(dict)
            adjustments = list(
                db.scalars(select(Correction).where(Correction.org_id == user.org_id, Correction.run_id == run.id))
            )
            sheets["Adjustments"] = [
                ["Source record", "Field", "Original", "Proposed", "Status", "Reason", "Review note"],
                *[[c.row_id, c.field, c.before, c.after, c.status, c.reason, c.review_note] for c in adjustments],
            ]
            for correction in adjustments:
                if correction.status == "approved":
                    changes[correction.row_id][correction.field] = correction.after
        if report in {"corrected.xlsx", "employees.xlsx"}:
            fields = [field for field in FIELDS if any(field in row["values"] for row in rows)]
            corrected = [["Source row", "Validation status", *fields]]
            for row in rows:
                v = (
                    apply_adjustments(row["values"], changes[row["id"]])
                    if report == "corrected.xlsx"
                    else row["values"]
                )
                corrected.append(
                    [
                        row["source_row"],
                        "Invalid" if row["errors"] else "Valid",
                        *[Decimal(v[k]) if k in NUMERIC and k in v else v.get(k) for k in fields],
                    ]
                )
            sheets["Corrected payroll" if report == "corrected.xlsx" else "Employee records"] = corrected
        output = workbook_file(sheets)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    audit(db, user, request, "report.generated", "run", run.id, report=report)
    notice(db, user.org_id, "Payroll audit report generated", "report", "/reports")
    db.commit()
    return download(output, f"payguard-{run.period}-{report}", mime)
