import json
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import case, func, or_, select

from .config import DEMO_MODE, ROOT
from .demo_data import month_offset
from .models import Anomaly, InvestigationNote, PayrollRow, Run
from .runs import live_summary, records_for, run_data
from .security import DB, Actor, owned

router = APIRouter(tags=["Intelligence"])


def anomaly_data(item, row=None):
    return {
        "id": item.id,
        "run_id": item.run_id,
        "row_id": item.row_id,
        "employee_id": item.employee_id,
        "department": item.department,
        "title": item.title,
        "kind": item.kind,
        "severity": item.severity,
        "score": item.score,
        "amount": str(item.amount) if item.amount is not None else None,
        "status": item.status,
        "evidence": item.evidence,
        "created_at": item.created_at,
        "row": row.values if row else None,
        "source_row": row.source_row if row else None,
    }


def latest_runs(db, org_id, limit=30):
    result = {}
    for run in db.scalars(
        select(Run)
        .where(Run.org_id == org_id, Run.status == "completed")
        .order_by(Run.period.desc(), Run.created_at.desc(), Run.id.desc())
        .limit(400)
    ):
        result.setdefault(run.period, run)
        if len(result) == limit:
            break
    return list(reversed(result.values()))


@router.get("/anomalies")
def anomalies(
    user: Actor,
    db: DB,
    run_id: str,
    q: str = Query("", max_length=100),
    severity: str = "",
    kind: str = "",
    department: str = "",
    status: str = "",
    sort: Literal["score", "amount", "employee", "severity"] = "score",
    direction: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1, le=10000),
    size: int = Query(15, ge=1, le=100),
):
    run = owned(db, Run, user, run_id)
    filters = [Anomaly.org_id == user.org_id, Anomaly.run_id == run.id]
    if q.strip():
        filters.append(
            or_(
                Anomaly.title.icontains(q, autoescape=True),
                Anomaly.employee_id.icontains(q, autoescape=True),
                Anomaly.department.icontains(q, autoescape=True),
            )
        )
    for col, value in [
        (Anomaly.severity, severity),
        (Anomaly.kind, kind),
        (Anomaly.department, department),
        (Anomaly.status, status),
    ]:
        if value:
            filters.append(col == value)
    order = {
        "employee": Anomaly.employee_id,
        "amount": func.abs(Anomaly.amount),
        "score": Anomaly.score,
        "severity": case(
            (Anomaly.severity == "critical", 4),
            (Anomaly.severity == "high", 3),
            (Anomaly.severity == "moderate", 2),
            else_=1,
        ),
    }[sort]
    total = db.scalar(select(func.count()).select_from(Anomaly).where(*filters))
    rows = db.execute(
        select(Anomaly, PayrollRow)
        .join(PayrollRow, PayrollRow.id == Anomaly.row_id)
        .where(*filters)
        .order_by(
            (order.desc() if direction == "desc" else order.asc()).nulls_last(), Anomaly.employee_id, Anomaly.id
        )
        .offset((page - 1) * size)
        .limit(size)
    )
    return {"items": [anomaly_data(a, r) for a, r in rows], "total": total, "page": page, "size": size}


@router.get("/anomalies/{anomaly_id}")
def anomaly_detail(anomaly_id: str, user: Actor, db: DB):
    item = owned(db, Anomaly, user, anomaly_id)
    related = list(
        db.scalars(
            select(Anomaly)
            .where(
                Anomaly.org_id == user.org_id,
                Anomaly.run_id == item.run_id,
                Anomaly.row_id == item.row_id,
                Anomaly.id != item.id,
            )
            .order_by(Anomaly.score.desc())
        )
    )
    row = db.get(PayrollRow, item.row_id)
    notes = db.scalars(
        select(InvestigationNote)
        .where(InvestigationNote.org_id == user.org_id, InvestigationNote.anomaly_id == item.id)
        .order_by(InvestigationNote.created_at, InvestigationNote.id)
    )
    hypotheses = {
        "pf-rate": "A deduction input or configured rate may differ.",
        "overtime-reconcile": "Timesheet hours, hourly rate or recorded pay may differ.",
        "duplicate-payment": "A reference may have been copied or reused.",
        "net-reconcile": "A gross or deduction component may feed multiple reconciliation flags.",
        "gross-reconcile": "A mapped earning or formula may be incomplete.",
        "salary-increase": "A documented salary revision or mapping error may explain the change.",
    }
    hypothesis = hypotheses.get(
        item.evidence.get("rule_key"), "Check whether policy, source data or context explains the difference."
    )
    return {
        **anomaly_data(item, row),
        "related": [anomaly_data(other) for other in related],
        "hypothesis": hypothesis,
        "outcomes": row.evaluations,
        "notes": [
            {
                "note": note.note,
                "status": note.status,
                "created_at": note.created_at,
                "confirmed_cause": note.confirmed_cause,
            }
            for note in notes
        ],
    }


def department_values(records, anomalies, amounts):
    data = defaultdict(
        lambda: {"records": 0, "payroll": Decimal(0), "exposure": Decimal(0), "flagged": set(), "critical": 0}
    )
    for row in records:
        v = row["values"]
        dep = data[v.get("department", "Unassigned")]
        dep["records"] += 1
        if not row["errors"]:
            dep["payroll"] += Decimal(v.get("net_salary", "0"))
        dep["exposure"] += abs(amounts.get(row["source_row"], Decimal(0)))
    for item in anomalies:
        dep = data[item.department]
        dep["flagged"].add(item.row_id)
        dep["critical"] += item.severity == "critical"
    return [
        {
            "name": key,
            "records": v["records"],
            "payroll": str(v["payroll"]),
            "exposure": str(v["exposure"]),
            "flagged": len(v["flagged"]),
            "critical": v["critical"],
            "rate": round(100 * len(v["flagged"]) / max(v["records"], 1), 2),
        }
        for key, v in sorted(data.items(), key=lambda pair: (-len(pair[1]["flagged"]), pair[0]))
    ]


@router.get("/analytics/dashboard")
def dashboard(user: Actor, db: DB, run_id: str | None = None):
    history = latest_runs(db, user.org_id)
    run = owned(db, Run, user, run_id) if run_id else (history[-1] if history else None)
    trend = [
        {
            "period": r.period,
            **{key: r.metrics.get(key) for key in ("payroll", "flagged", "events", "exposure", "invalid")},
        }
        for r in history
        if not run or r.period <= run.period
    ]
    if not run or run.status != "completed":
        return {"run": run_data(run) if run else None, "metrics": None, "trend": trend, "departments": []}
    metrics, records, items, amounts = live_summary(db, run)
    prior = next((r for r in reversed(history) if r.period < run.period), None)
    latest = sorted(items, key=lambda item: (-item.score, item.employee_id, item.title))[:7]
    return {
        "run": run_data(run),
        "metrics": metrics,
        "trend": trend,
        "departments": department_values(records, items, amounts),
        "recent": [anomaly_data(a) for a in latest],
        "previous": {"period": prior.period, "metrics": prior.metrics} if prior else None,
    }


@router.get("/analytics/employees")
def employees(user: Actor, db: DB, run_id: str, q: str = Query("", max_length=100), page: int = Query(1, ge=1)):
    run = owned(db, Run, user, run_id)
    filters = [PayrollRow.run_id == run.id]
    if q:
        filters.append(
            or_(
                PayrollRow.employee_id.icontains(q, autoescape=True),
                PayrollRow.department.icontains(q, autoescape=True),
            )
        )
    rows = db.scalars(
        select(PayrollRow)
        .where(*filters)
        .order_by(PayrollRow.employee_id, PayrollRow.id)
        .offset((page - 1) * 25)
        .limit(25)
    )
    return {
        "total": db.scalar(select(func.count()).select_from(PayrollRow).where(*filters)),
        "items": [
            {"row_id": r.id, **r.values, "source_row": r.source_row, "invalid": bool(r.errors)} for r in rows
        ],
    }


@router.get("/analytics/employees/{employee_id}")
def employee_history(employee_id: str, user: Actor, db: DB):
    run_list = latest_runs(db, user.org_id)
    index = {run.id: run.period for run in run_list}
    rows = db.scalars(
        select(PayrollRow).where(PayrollRow.run_id.in_(index), PayrollRow.employee_id == employee_id)
    )
    return sorted(
        [{"period": index[r.run_id], **r.values, "invalid": bool(r.errors)} for r in rows],
        key=lambda row: row["period"],
    )


@router.get("/analytics/distributions")
def distributions(run_id: str, user: Actor, db: DB):
    run = owned(db, Run, user, run_id)
    records = [r["values"] for r in records_for(db, run.id) if not r["errors"]]
    brackets = Counter(int(Decimal(r["net_salary"]) // 20000) * 20000 for r in records if r.get("net_salary"))
    return {
        "salary": [{"minimum": k, "count": v} for k, v in sorted(brackets.items())],
        "overtime": [
            {
                "hours": r["overtime_hours"],
                "amount": r["overtime_amount"],
                "department": r.get("department", "Unassigned"),
            }
            for r in records[:1000]
            if r.get("overtime_hours") is not None and r.get("overtime_amount") is not None
        ],
    }


def forecast_candidates(values, step):
    size = len(values)
    average = sum(values[-3:]) / min(size, 3)
    x_mid = Decimal(size - 1) / 2
    y_mid = sum(values) / size
    scale = sum((Decimal(i) - x_mid) ** 2 for i in range(size))
    slope = sum((Decimal(i) - x_mid) * (v - y_mid) for i, v in enumerate(values)) / scale if scale else Decimal(0)
    return {
        "Last period": values[-1],
        "Three-period moving average": average,
        "Linear trend": y_mid + slope * (Decimal(size - 1 + step) - x_mid),
    }


@router.get("/analytics/forecast")
def forecast(
    user: Actor,
    db: DB,
    measure: Literal["payroll", "overtime", "department"] = "payroll",
    department: str = Query("", max_length=120),
    budget: Decimal | None = Query(None, ge=0, le=10**16),
):
    completed = latest_runs(db, user.org_id, 12)
    points = []
    for run in completed:
        if measure == "payroll":
            total = run.metrics.get("payroll")
        else:
            rows = [row["values"] for row in records_for(db, run.id) if not row["errors"]]
            fields = (
                [Decimal(row["overtime_amount"]) for row in rows if "overtime_amount" in row]
                if measure == "overtime"
                else [
                    Decimal(row["net_salary"])
                    for row in rows
                    if row.get("department") == department and "net_salary" in row
                ]
            )
            total = sum(fields) if fields else None
        if total is not None:
            points.append((run.period, Decimal(total)))
    if len(points) < 4:
        return {"available": False, "reason": "At least four completed payroll periods are needed."}
    values = [value for _, value in points]
    errors = defaultdict(list)
    for index in range(3, len(values)):
        for name, estimate in forecast_candidates(values[:index], 1).items():
            errors[name].append(values[index] - estimate)
    diagnostics = [
        {
            "method": name,
            "mae": sum(abs(v) for v in residuals) / len(residuals),
            "rmse": (sum(v * v for v in residuals) / len(residuals)).sqrt(),
        }
        for name, residuals in errors.items()
    ]
    diagnostics.sort(key=lambda model: model["mae"])
    best = diagnostics[0]
    horizon = []
    for index in range(1, 4):
        estimate = max(Decimal(0), forecast_candidates(values, index)[best["method"]])
        horizon.append(
            {
                "period": month_offset(points[-1][0], index),
                "estimate": str(estimate.quantize(Decimal(".01"))),
                "budget_variance": str((estimate - budget).quantize(Decimal(".01")))
                if budget is not None
                else None,
            }
        )
    return {
        "available": True,
        "method": best["method"],
        "observations": len(points),
        "comparison": diagnostics,
        "assumptions": "Available completed periods are treated as equally spaced. A short series provides illustrative estimates.",
        "history": [{"period": period, "payroll": str(total)} for period, total in points],
        "forecast": horizon,
    }


@router.get("/analytics/model")
def models(run_id: str, user: Actor, db: DB):
    run = owned(db, Run, user, run_id)
    if run.status != "completed":
        raise HTTPException(409, "Select a completed payroll run")
    return {
        "metadata": run.metrics.get("model", {}),
        "detectors": run.metrics.get("detectors", {}),
        "overlap": run.metrics.get("detector_overlap", {}),
        "outcomes": run.metrics.get("outcomes", {}),
        "processing_ms": run.metrics.get("processing_ms"),
    }


@router.get("/evaluation")
def model_evaluation(_user: Actor):
    evidence = ROOT / "data" / "evaluation.json"
    if not DEMO_MODE or not evidence.is_file():
        raise HTTPException(404, "Fictional evaluation evidence is unavailable")
    return json.loads(evidence.read_text(encoding="utf-8"))
