import argparse
import csv
import hashlib
from pathlib import Path

from sqlalchemy import delete, select

from .config import DEMO_MODE, ROOT
from .database import SessionLocal
from .demo_data import CURRENT_PERIOD, csv_bytes, generate, month_offset
from .models import (
    Anomaly,
    Audit,
    Conversation,
    ConversationMessage,
    Correction,
    Import,
    InvestigationNote,
    KnowledgeChunk,
    KnowledgeDocument,
    LoginSession,
    MappingProfile,
    Notification,
    NotificationRead,
    Organization,
    PayrollRow,
    Rule,
    RuleVersion,
    Run,
    Scenario,
    User,
)
from .payroll import normalize, read_workbook, suggest
from .rules import catalog
from .runs import create_run, run_job
from .security import PASSWORDS

DEMO_ORG = "Meridian People Operations"
DEMO_PASSWORD = "PayGuard-Demo-2026!"
DEMO_ACCOUNTS = [
    ("Aditi Sharma", "admin@payguard.demo", "administrator"),
    ("Neha Kapoor", "manager@payguard.demo", "manager"),
    ("Arjun Mehta", "analyst@payguard.demo", "analyst"),
    ("Isha Rao", "auditor@payguard.demo", "auditor"),
    ("Dev Malik", "approver@payguard.demo", "approver"),
]


def seed_rules(db, user):
    for entry in catalog():
        data = dict(entry)
        key = data.pop("key")
        if db.scalar(select(Rule.id).where(Rule.org_id == user.org_id, Rule.key == key)):
            continue
        rule = Rule(org_id=user.org_id, key=key, active_version=1, latest_version=1)
        db.add(rule)
        db.flush()
        db.add(RuleVersion(org_id=user.org_id, rule_id=rule.id, version=1, definition=data, author_id=user.id))


def install_demo(history=12):
    with SessionLocal() as db:
        org = db.scalar(select(Organization).where(Organization.name == DEMO_ORG))
        if not org:
            org = Organization(name=DEMO_ORG, settings={"currency": "INR", "notifications": True})
            db.add(org)
            db.flush()
        for name, email, role in DEMO_ACCOUNTS:
            if not db.scalar(select(User).where(User.email == email)):
                db.add(
                    User(
                        org_id=org.id,
                        name=name,
                        email=email,
                        role=role,
                        password_hash=PASSWORDS.hash(DEMO_PASSWORD),
                    )
                )
        db.flush()
        user = db.scalar(select(User).where(User.org_id == org.id, User.role == "manager"))
        seed_rules(db, user)
        db.commit()
        for offset in range(-history, 1):
            period = month_offset(CURRENT_PERIOD, offset)
            if db.scalar(select(Run.id).where(Run.org_id == org.id, Run.period == period)):
                continue
            raw = csv_bytes(generate(period, planted=offset == 0)[0])
            sheets = read_workbook("sample.csv", raw)
            records = normalize(sheets["CSV"], suggest(sheets["CSV"]["headers"]), period)
            source = Import(
                org_id=org.id,
                filename=f"meridian-payroll-{period}.csv",
                content_hash=hashlib.sha256(raw).hexdigest(),
                sheets=sheets,
                original=raw,
                uploaded_by=user.id,
            )
            db.add(source)
            db.flush()
            run = create_run(
                db,
                user,
                period,
                f"Meridian payroll · {period}",
                records,
                source.id,
                options={"silent": offset < 0, "use_models": offset == 0},
            )
            db.commit()
            run_job(run.id)


def reset_demo():
    with SessionLocal() as db:
        org = db.scalar(select(Organization).where(Organization.name == DEMO_ORG))
        if not org:
            return
        db.execute(
            delete(NotificationRead).where(
                NotificationRead.notification_id.in_(select(Notification.id).where(Notification.org_id == org.id))
            )
        )
        for model in (
            Audit,
            Scenario,
            Correction,
            InvestigationNote,
            Anomaly,
            Notification,
            ConversationMessage,
            Conversation,
            KnowledgeChunk,
            KnowledgeDocument,
        ):
            db.execute(delete(model).where(model.org_id == org.id))
        db.execute(delete(PayrollRow).where(PayrollRow.run_id.in_(select(Run.id).where(Run.org_id == org.id))))
        db.execute(delete(Run).where(Run.org_id == org.id))
        for model in (Import, MappingProfile, RuleVersion, Rule, LoginSession, User):
            db.execute(delete(model).where(model.org_id == org.id))
        db.delete(org)
        db.commit()


def datasets(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    rows, truth = generate(planted=True)
    (directory / "current-300.csv").write_bytes(csv_bytes(rows))
    (directory / "clean-300.csv").write_bytes(csv_bytes(generate()[0]))
    (directory / "malformed.csv").write_text(
        "EmployeeCode,BasicPay,NetPay\nX1,abc,100\n\n,150,100\n", encoding="utf-8"
    )
    with (directory / "ground-truth.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("source_row", "employee_id", "category"))
        writer.writeheader()
        writer.writerows(truth)
    for i in range(-12, 0):
        period = month_offset(CURRENT_PERIOD, i)
        (directory / f"history-{period}.csv").write_bytes(csv_bytes(generate(period)[0]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--history", type=int, default=12, choices=range(13))
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--confirm")
    args = parser.parse_args()
    if not DEMO_MODE:
        parser.error("Set PAYGUARD_DEMO=1 for fictional demo setup")
    if args.reset:
        if args.confirm != "RESET-FICTIONAL-DEMO":
            parser.error("Reset requires --confirm RESET-FICTIONAL-DEMO")
        reset_demo()
    install_demo(args.history)
    if args.generate:
        datasets(ROOT / "data" / "generated")
    print("Fictional demo prepared. Use manager@payguard.demo or an account listed in README.md.")
