from collections import Counter
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from .models import Rule, RuleVersion, Run, Scenario
from .rules import RuleDraft, contexts, evaluate
from .runs import active_rules, history_context, previous_records, records_for
from .security import DB, GOVERN, Actor, audit, notice, owned, permit

router = APIRouter(tags=["Rules"])


class Revision(BaseModel):
    definition: RuleDraft
    version: int = Field(ge=1)


class VersionAction(BaseModel):
    version: int = Field(ge=1)


class Simulation(BaseModel):
    run_id: str
    rule_id: str | None = None
    definition: RuleDraft
    name: str | None = Field(default=None, min_length=2, max_length=100)


def versions_for(db, org_id, rule_id):
    return list(
        db.scalars(
            select(RuleVersion)
            .where(RuleVersion.org_id == org_id, RuleVersion.rule_id == rule_id)
            .order_by(RuleVersion.version.desc())
        )
    )


def rule_json(rule, versions):
    latest = next(v for v in versions if v.version == rule.latest_version)
    return {
        "id": rule.id,
        "key": rule.key,
        "active_version": rule.active_version,
        "latest_version": rule.latest_version,
        "definition": latest.definition,
        "active_definition": next((v.definition for v in versions if v.version == rule.active_version), None),
        "versions": [
            {"version": v.version, "definition": v.definition, "created_at": v.created_at} for v in versions
        ],
    }


@router.get("/rules")
def list_rules(user: Actor, db: DB):
    rules = list(db.scalars(select(Rule).where(Rule.org_id == user.org_id).order_by(Rule.created_at, Rule.key)))
    all_versions = list(
        db.scalars(
            select(RuleVersion).where(RuleVersion.org_id == user.org_id).order_by(RuleVersion.version.desc())
        )
    )
    return [rule_json(rule, [v for v in all_versions if v.rule_id == rule.id]) for rule in rules]


@router.post("/rules", status_code=201)
def add_rule(body: RuleDraft, request: Request, user: Actor, db: DB):
    from .models import uid

    permit(user, GOVERN)
    rule = Rule(org_id=user.org_id, key=f"custom-{uid()[:12]}", latest_version=1)
    db.add(rule)
    db.flush()
    draft = RuleVersion(
        org_id=user.org_id,
        rule_id=rule.id,
        version=1,
        author_id=user.id,
        definition={**body.model_dump(), "source": "Organization custom"},
    )
    db.add(draft)
    audit(db, user, request, "rule.draft_created", "rule", rule.id, version=1)
    db.commit()
    return rule_json(rule, [draft])


@router.put("/rules/{rule_id}")
def revise(rule_id: str, body: Revision, request: Request, user: Actor, db: DB):
    permit(user, GOVERN)
    rule = owned(db, Rule, user, rule_id, lock=True)
    previous = versions_for(db, user.org_id, rule_id)
    if rule.latest_version != body.version:
        raise HTTPException(409, "Rule changed. Refresh before editing.")
    next_version = body.version + 1
    changed = db.execute(
        update(Rule)
        .where(Rule.id == rule.id, Rule.latest_version == body.version)
        .values(latest_version=next_version)
    ).rowcount
    if changed != 1:
        raise HTTPException(409, "Rule changed. Refresh before editing.")
    source = previous[0].definition["source"]
    if source in {"IMS confirmed", "Provisional starter", "PayGuard original"}:
        source += " · customized"
    db.add(
        RuleVersion(
            org_id=user.org_id,
            rule_id=rule_id,
            version=next_version,
            definition={**body.definition.model_dump(), "source": source},
            author_id=user.id,
        )
    )
    audit(db, user, request, "rule.revised", "rule", rule.id, version=next_version)
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "Rule revision already exists") from exc
    return rule_json(rule, versions_for(db, user.org_id, rule.id))


@router.post("/rules/{rule_id}/publish")
def publish(rule_id: str, body: VersionAction, request: Request, user: Actor, db: DB):
    permit(user, GOVERN)
    rule = owned(db, Rule, user, rule_id, lock=True)
    versions = versions_for(db, user.org_id, rule_id)
    selected = next((version for version in versions if version.version == body.version), None)
    if selected is None:
        raise HTTPException(404, "Rule version is unavailable")
    if rule.key.startswith("ai-"):
        definition = RuleDraft.model_validate(
            {k: v for k, v in selected.definition.items() if k != "source"}
        ).model_dump()
        recent = db.scalars(
            select(Scenario)
            .where(Scenario.org_id == user.org_id, Scenario.user_id == user.id)
            .order_by(Scenario.created_at.desc())
            .limit(200)
        )
        if not any(s.definition == {"rule_id": rule.id, "definition": definition} for s in recent):
            raise HTTPException(409, "Simulate this AI-assisted version before publication")
    duplicate = any(
        r["key"] != rule.key
        and r["condition"] == selected.definition["condition"]
        and r.get("applicability") == selected.definition.get("applicability")
        for r in active_rules(db, user.org_id)
    )
    rule.active_version = selected.version
    audit(db, user, request, "rule.published", "rule", rule.id, version=selected.version)
    notice(db, user.org_id, f"{selected.definition['name']} published", "rules", "/rules")
    db.commit()
    return {
        **rule_json(rule, versions),
        "warning": "An active rule already has the same conditions." if duplicate else None,
    }


@router.post("/rules/{rule_id}/disable")
def disable(rule_id: str, request: Request, user: Actor, db: DB):
    permit(user, GOVERN)
    rule = owned(db, Rule, user, rule_id, lock=True)
    rule.active_version = None
    audit(db, user, request, "rule.disabled", "rule", rule.id)
    db.commit()
    return rule_json(rule, versions_for(db, user.org_id, rule.id))


def simulate_rule(db, run, proposed, baseline=None):
    records = records_for(db, run.id)
    history = history_context(previous_records(db, run))
    new = {}
    old = set()
    unchanged = 0
    not_evaluated = 0
    by_department = Counter()
    delta = Decimal(0)
    for row, ctx in zip(records, contexts(records, history)):
        number = row["source_row"]
        if row["errors"]:
            not_evaluated += 1
            continue
        baseline_result = evaluate(baseline, ctx) if baseline else {}
        if baseline_result.get("outcome") == "failed":
            old.add(number)
        result = evaluate(proposed, ctx)
        if result["outcome"] in {"evaluation_error", "not_evaluated"}:
            not_evaluated += 1
        if result["outcome"] != "failed":
            continue
        if number in old:
            unchanged += 1
        department = ctx.get("department", "Unassigned")
        by_department[department] += 1
        if proposed.get("financial_field") and result.get("difference") is not None:
            delta += abs(Decimal(result["difference"]))
        new[number] = {"row": number, "employee_id": ctx.get("employee_id"), "department": department, **result}
    return {
        "baseline": len(old),
        "proposed": len(new),
        "newly_flagged": len(new.keys() - old),
        "no_longer_flagged": len(old - new.keys()),
        "unchanged": unchanged,
        "not_evaluated": not_evaluated,
        "potential_delta": str(delta) if proposed.get("financial_field") else None,
        "departments": dict(by_department),
        "rows": list(new.values())[:100],
        "severity": proposed["severity"],
    }


@router.post("/simulations")
def simulate(body: Simulation, request: Request, user: Actor, db: DB):
    permit(user, GOVERN)
    run = owned(db, Run, user, body.run_id)
    if run.status != "completed":
        raise HTTPException(409, "Select a completed payroll run")
    baseline = None
    if body.rule_id:
        rule = owned(db, Rule, user, body.rule_id)
        baseline = next((r for r in run.rules if r["key"] == rule.key), None)
    result = simulate_rule(db, run, body.definition.model_dump(), baseline)
    if body.name or (body.rule_id and rule.key.startswith("ai-")):
        scenario = Scenario(
            org_id=user.org_id,
            run_id=run.id,
            user_id=user.id,
            name=body.name or "",
            definition={"rule_id": body.rule_id, "definition": body.definition.model_dump()},
            result=result,
        )
        db.add(scenario)
        db.flush()
        audit(
            db,
            user,
            request,
            "simulation.saved" if body.name else "simulation.completed",
            "simulation",
            scenario.id,
        )
    else:
        audit(db, user, request, "simulation.completed", "run", run.id, rule_id=body.rule_id)
    db.commit()
    return result


@router.get("/simulations")
def simulations(user: Actor, db: DB):
    permit(user, GOVERN)
    return [
        {
            "id": item.id,
            "name": item.name,
            "run_id": item.run_id,
            "result": item.result,
            "definition": item.definition,
        }
        for item in db.scalars(
            select(Scenario)
            .where(Scenario.org_id == user.org_id, Scenario.name != "")
            .order_by(Scenario.created_at.desc())
            .limit(40)
        )
    ]
