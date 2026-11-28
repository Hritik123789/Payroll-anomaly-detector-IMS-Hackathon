from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from .models import Anomaly, Audit, Correction, InvestigationNote, PayrollRow, now
from .payroll import DEDUCTIONS, EARNINGS, MONEY, amount
from .security import DB, GOVERN, REVIEW, Actor, audit, notice, owned, permit

router = APIRouter(tags=["Governance"])


class Proposal(BaseModel):
    anomaly_id: str
    field: str
    value: str = Field(max_length=40)
    reason: str = Field(min_length=6, max_length=1000)


class Decision(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str = Field(min_length=4, max_length=1000)


class FindingStatus(BaseModel):
    status: Literal["open", "in_review", "dismissed", "clarification"]
    note: str = Field(min_length=4, max_length=1000)
    confirmed_cause: str | None = Field(default=None, max_length=100)


def correction_view(item):
    return {
        "id": item.id,
        "number": item.id[:8].upper(),
        "anomaly_id": item.anomaly_id,
        "run_id": item.run_id,
        "field": item.field,
        "before": str(item.before),
        "after": str(item.after),
        "status": item.status,
        "reason": item.reason,
        "requested_by": item.requested_by,
        "reviewed_by": item.reviewed_by,
        "review_note": item.review_note,
        "created_at": item.created_at,
        "reviewed_at": item.reviewed_at,
    }


def apply_adjustments(values, changes):
    result = dict(values)
    gross_change = sum((v - Decimal(values[k]) for k, v in changes.items() if k in EARNINGS), Decimal(0))
    deduction_change = sum((v - Decimal(values[k]) for k, v in changes.items() if k in DEDUCTIONS), Decimal(0))
    for key, value in changes.items():
        result[key] = str(amount(value))
    if gross_change and "gross_salary" in values and "gross_salary" not in changes:
        result["gross_salary"] = str(Decimal(values["gross_salary"]) + gross_change)
    if deduction_change and "total_deductions" in values and "total_deductions" not in changes:
        result["total_deductions"] = str(Decimal(values["total_deductions"]) + deduction_change)
    relevant = set(changes).intersection((*EARNINGS, *DEDUCTIONS, "gross_salary", "total_deductions"))
    if relevant and "net_salary" not in changes and {"gross_salary", "total_deductions"} <= result.keys():
        result["net_salary"] = str(Decimal(result["gross_salary"]) - Decimal(result["total_deductions"]))
    return result


def proposal_values(body, user, db, lock=False):
    finding = owned(db, Anomaly, user, body.anomaly_id, lock=lock)
    row = db.get(PayrollRow, finding.row_id, with_for_update=lock)
    if row.errors:
        raise HTTPException(409, "Repair structural errors and reimport this payroll record")
    if body.field not in MONEY or body.field not in row.values:
        raise HTTPException(422, "Choose a mapped monetary payroll field")
    proposed, original = amount(body.value), amount(row.values[body.field])
    if proposed == original:
        raise HTTPException(422, "The proposed value matches the source value")
    updated = apply_adjustments(row.values, {body.field: proposed})
    changes = {
        key: {"before": row.values[key], "after": updated[key]}
        for key in updated
        if key in row.values and row.values[key] != updated[key]
    }
    return finding, row, original, proposed, changes


@router.get("/corrections")
def corrections(user: Actor, db: DB, run_id: str | None = None):
    permit(user, GOVERN | REVIEW | {"auditor"})
    query = (
        select(Correction, Anomaly)
        .join(Anomaly, Anomaly.id == Correction.anomaly_id)
        .where(Correction.org_id == user.org_id)
    )
    if run_id:
        query = query.where(Correction.run_id == run_id)
    return [
        {**correction_view(c), "employee_id": finding.employee_id, "finding": finding.title}
        for c, finding in db.execute(query.order_by(Correction.created_at.desc()).limit(200))
    ]


@router.post("/corrections/preview")
def preview(body: Proposal, user: Actor, db: DB):
    permit(user, GOVERN)
    _, _, original, proposed, changes = proposal_values(body, user, db)
    return {"before": str(original), "after": str(proposed), "delta": str(proposed - original), "related": changes}


@router.post("/corrections", status_code=201)
def propose(body: Proposal, request: Request, user: Actor, db: DB):
    permit(user, GOVERN)
    finding, row, original, proposed, _ = proposal_values(body, user, db, lock=True)
    if finding.status in {"resolved", "dismissed", "pending_approval"}:
        raise HTTPException(409, "This finding already has a resolution or pending adjustment")
    conflict = db.scalar(
        select(Correction.id).where(
            Correction.org_id == user.org_id,
            Correction.row_id == row.id,
            Correction.field == body.field,
            Correction.status.in_(["pending", "approved"]),
        )
    )
    if conflict:
        raise HTTPException(409, "A pending or approved adjustment already exists for this field")
    claimed = db.execute(
        update(Anomaly)
        .where(Anomaly.id == finding.id, Anomaly.status == finding.status)
        .values(status="pending_approval")
    ).rowcount
    if claimed != 1:
        raise HTTPException(409, "This finding was updated by another reviewer")
    item = Correction(
        org_id=user.org_id,
        run_id=finding.run_id,
        anomaly_id=finding.id,
        row_id=row.id,
        field=body.field,
        before=original,
        after=proposed,
        reason=body.reason,
        requested_by=user.id,
    )
    db.add(item)
    db.flush()
    audit(db, user, request, "correction.proposed", "correction", item.id, field=body.field)
    notice(db, user.org_id, "Payroll correction awaiting approval", "approval", "/approvals")
    db.commit()
    return correction_view(item)


@router.post("/corrections/{correction_id}/decision")
def decide(correction_id: str, body: Decision, request: Request, user: Actor, db: DB):
    permit(user, REVIEW)
    item = owned(db, Correction, user, correction_id, lock=True)
    if item.requested_by == user.id:
        raise HTTPException(403, "A different authorized reviewer must decide this correction")
    if item.status != "pending":
        raise HTTPException(409, "This adjustment was already reviewed")
    db.get(PayrollRow, item.row_id, with_for_update=True)
    if body.decision == "approved" and db.scalar(
        select(Correction.id).where(
            Correction.org_id == user.org_id,
            Correction.row_id == item.row_id,
            Correction.field == item.field,
            Correction.status == "approved",
        )
    ):
        raise HTTPException(409, "An approved adjustment already exists for this field")
    changed = db.execute(
        update(Correction)
        .where(Correction.id == item.id, Correction.status == "pending")
        .values(status=body.decision, reviewed_by=user.id, reviewed_at=now(), review_note=body.note)
    ).rowcount
    if changed != 1:
        raise HTTPException(409, "This adjustment was already reviewed")
    finding = owned(db, Anomaly, user, item.anomaly_id)
    review = finding.evidence
    same_field = review.get("financial_field") == item.field
    if (
        body.decision == "approved"
        and same_field
        and review.get("expected") is not None
        and amount(review["expected"]) == item.after
    ):
        finding.status = "resolved"
    else:
        finding.status = "in_review" if body.decision == "approved" else "open"
    audit(db, user, request, f"correction.{body.decision}", "correction", item.id)
    notice(db, user.org_id, f"Payroll correction {body.decision}", "approval", "/corrections")
    db.commit()
    return correction_view(item)


@router.patch("/anomalies/{anomaly_id}/status")
def finding_state(anomaly_id: str, body: FindingStatus, request: Request, user: Actor, db: DB):
    permit(user, GOVERN)
    item = owned(db, Anomaly, user, anomaly_id, lock=True)
    if item.status == "pending_approval":
        raise HTTPException(409, "Review the pending adjustment first")
    item.status = body.status
    item.evidence = {**item.evidence, "review_note": body.note}
    db.add(
        InvestigationNote(
            org_id=user.org_id,
            anomaly_id=item.id,
            author_id=user.id,
            status=body.status,
            note=body.note,
            confirmed_cause=body.confirmed_cause,
        )
    )
    audit(
        db,
        user,
        request,
        "anomaly.review_updated",
        "anomaly",
        item.id,
        status=body.status,
        cause_recorded=bool(body.confirmed_cause),
    )
    db.commit()
    return {"ok": True}


@router.get("/audit")
def audit_events(user: Actor, db: DB):
    permit(user, GOVERN | {"auditor"})
    return [
        {
            "id": event.id,
            "action": event.action,
            "resource": event.resource,
            "resource_id": event.resource_id,
            "actor": event.actor,
            "details": event.details,
            "request_id": event.request_id,
            "created_at": event.created_at,
        }
        for event in db.scalars(
            select(Audit)
            .where(Audit.org_id == user.org_id)
            .order_by(Audit.created_at.desc(), Audit.id.desc())
            .limit(250)
        )
    ]
