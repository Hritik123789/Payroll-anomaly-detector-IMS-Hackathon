from collections import defaultdict
from pathlib import Path
from time import perf_counter

from sqlalchemy import insert, select, update

from .config import MODEL_STORE
from .database import SessionLocal
from .detection import exposure, review_records, summarize
from .models import Anomaly, Audit, Correction, Organization, PayrollRow, Rule, RuleVersion, Run, now, uid
from .security import notice


def active_rules(db, org_id):
    pairs = db.execute(
        select(Rule, RuleVersion)
        .join(RuleVersion, (RuleVersion.rule_id == Rule.id) & (RuleVersion.version == Rule.active_version))
        .where(Rule.org_id == org_id, RuleVersion.org_id == org_id)
        .order_by(Rule.key)
    )
    return [{**version.definition, "key": rule.key, "version": version.version} for rule, version in pairs]


def records_for(db, run_id):
    return [
        {"id": row.id, "source_row": row.source_row, "values": row.values, "errors": row.errors}
        for row in db.scalars(
            select(PayrollRow).where(PayrollRow.run_id == run_id).order_by(PayrollRow.source_row)
        )
    ]


def previous_records(db, run):
    previous = db.scalar(
        select(Run)
        .where(Run.org_id == run.org_id, Run.period < run.period, Run.status == "completed")
        .order_by(Run.period.desc(), Run.created_at.desc(), Run.id.desc())
        .limit(1)
    )
    return records_for(db, previous.id) if previous else []


def history_context(reference):
    return {
        row["values"]["employee_id"]: row["values"]
        for row in reference
        if not row["errors"] and row["values"].get("employee_id")
    }


def create_run(db, user, period, name, records, source=None, parent=None, options=None):
    settings = db.get(Organization, user.org_id).settings
    options = {**(options or {}), "risk": settings.get("risk", {})}
    run = Run(
        id=uid(),
        org_id=user.org_id,
        period=period,
        name=name,
        import_id=source,
        parent_id=parent,
        created_by=user.id,
        rules=active_rules(db, user.org_id),
        options=options or {},
        metrics={},
    )
    db.add(run)
    db.flush()
    db.execute(
        insert(PayrollRow),
        [
            {
                "run_id": run.id,
                "source_row": row["source_row"],
                "values": row["values"],
                "errors": row["errors"],
                "employee_id": row["values"].get("employee_id", ""),
                "department": row["values"].get("department", "Unassigned"),
            }
            for row in records
        ],
    )
    return run


def run_job(run_id: str):
    start = perf_counter()
    with SessionLocal() as db:
        claimed = db.execute(
            update(Run).where(Run.id == run_id, Run.status == "queued").values(status="processing", progress=20)
        ).rowcount
        db.commit()
        if not claimed:
            return
        try:
            run = db.get(Run, run_id)
            records, reference = records_for(db, run_id), previous_records(db, run)
            run.progress = 45
            db.commit()
            artifact = Path(MODEL_STORE, run.org_id, run.id + ".joblib") if MODEL_STORE else None
            events, metrics = review_records(
                records,
                run.rules,
                history_context(reference),
                reference,
                run.options.get("sensitivity", 1.0),
                run.options.get("use_models", True),
                artifact=artifact,
                capture=True,
                risk=run.options.get("risk"),
            )
            db.execute(
                update(PayrollRow), [{"id": row["id"], "evaluations": row["evaluations"]} for row in records]
            )
            if events:
                db.execute(
                    insert(Anomaly),
                    [
                        {
                            **event,
                            "org_id": run.org_id,
                            "run_id": run.id,
                            "row_id": row["id"],
                            "employee_id": row["values"].get("employee_id", ""),
                            "department": row["values"].get("department", "Unassigned"),
                        }
                        for row, event in events
                    ],
                )
            run.status = "completed"
            run.progress = 100
            run.metrics = {
                **metrics,
                "model": {**metrics["model"], "trained_at": now()},
                "job_ms": round((perf_counter() - start) * 1000),
            }
            if not run.options.get("silent"):
                notice(db, run.org_id, f"{run.name} analysis completed", "run", "/payroll-runs")
                if metrics["critical"]:
                    notice(
                        db, run.org_id, f"{metrics['critical']} critical anomaly events", "critical", "/anomalies"
                    )
                if metrics["invalid"]:
                    notice(
                        db,
                        run.org_id,
                        f"{metrics['invalid']} payroll rows require cleanup",
                        "validation",
                        "/anomalies",
                    )
            db.add(
                Audit(
                    org_id=run.org_id,
                    actor=run.created_by,
                    action="run.completed",
                    resource="run",
                    resource_id=run.id,
                    request_id=uid(),
                    details={"records": len(records), "events": len(events)},
                )
            )
            db.commit()
        except Exception:
            db.rollback()
            run = db.get(Run, run_id)
            run.status = "failed"
            run.issue = "Analysis could not complete. Retry the run or review the upload."
            notice(db, run.org_id, f"{run.name} analysis failed", "run", "/payroll-runs")
            db.commit()
            raise


def run_data(run):
    return {
        "id": run.id,
        "period": run.period,
        "name": run.name,
        "status": run.status,
        "progress": run.progress,
        "metrics": run.metrics,
        "issue": run.issue,
        "created_at": run.created_at,
        "parent_id": run.parent_id,
    }


def live_summary(db, run):
    records = records_for(db, run.id)
    index = {row["id"]: row for row in records}
    anomalies = list(db.scalars(select(Anomaly).where(Anomaly.run_id == run.id, Anomaly.org_id == run.org_id)))
    pairs = [
        (
            index[a.row_id],
            {
                "title": a.title,
                "kind": a.kind,
                "severity": a.severity,
                "status": a.status,
                "amount": a.amount,
                "evidence": a.evidence,
            },
        )
        for a in anomalies
    ]
    corrections = list(
        db.scalars(select(Correction).where(Correction.run_id == run.id, Correction.org_id == run.org_id))
    )
    score = defaultdict(int)
    for a in anomalies:
        if a.status not in {"resolved", "dismissed"}:
            score[a.row_id] = max(score[a.row_id], a.score)
    live = summarize(records, pairs)
    operational = {
        **live,
        "review_cleared": not score and not live["invalid"],
        "readiness": "Review required" if score or live["invalid"] else "Ready for review sign-off",
        "verified_corrections": sum(c.status == "approved" for c in corrections),
        "open_events": sum(a.status not in {"resolved", "dismissed"} for a in anomalies),
        "workflow": {
            status: sum(c.status == status for c in corrections) for status in ("pending", "approved", "rejected")
        },
    }
    return operational, records, anomalies, exposure(pairs)
