import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .models import LoginSession, Notification, NotificationRead, Organization, User
from .payroll import FIELDS
from .security import ADMIN, DB, PASSWORDS, Actor, audit, owned, permit

router = APIRouter(tags=["Administration"])


class NewUser(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=128)
    role: Literal["administrator", "manager", "analyst", "auditor", "approver"]


class UserState(BaseModel):
    active: bool


class RiskPolicy(BaseModel):
    per_signal: int = Field(default=4, ge=0, le=12)
    monetary_bonus: int = Field(default=5, ge=0, le=20)


class Settings(BaseModel):
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    aliases: dict[str, list[str]] = Field(default_factory=dict)
    notifications: bool = True
    risk: RiskPolicy = Field(default_factory=RiskPolicy)


def user_data(user):
    return {"id": user.id, "email": user.email, "name": user.name, "role": user.role, "active": user.active}


@router.get("/users")
def users(user: Actor, db: DB):
    permit(user, ADMIN)
    return [
        user_data(item) for item in db.scalars(select(User).where(User.org_id == user.org_id).order_by(User.name))
    ]


@router.post("/users", status_code=201)
def add_user(body: NewUser, request: Request, user: Actor, db: DB):
    permit(user, ADMIN)
    email = body.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "Enter a valid email address")
    item = User(
        org_id=user.org_id,
        email=email,
        name=body.name.strip(),
        role=body.role,
        password_hash=PASSWORDS.hash(body.password),
    )
    db.add(item)
    try:
        db.flush()
        audit(db, user, request, "user.created", "user", item.id, role=body.role)
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "This email is already registered") from exc
    return user_data(item)


@router.patch("/users/{user_id}")
def set_user(user_id: str, body: UserState, request: Request, user: Actor, db: DB):
    permit(user, ADMIN)
    if user_id == user.id:
        raise HTTPException(422, "Another administrator must change your account status")
    item = owned(db, User, user, user_id)
    item.active = body.active
    if not body.active:
        db.execute(delete(LoginSession).where(LoginSession.user_id == item.id))
    audit(db, user, request, "user.status", "user", item.id, active=body.active)
    db.commit()
    return user_data(item)


@router.get("/settings")
def read_settings(user: Actor, db: DB):
    org = db.get(Organization, user.org_id)
    allowed = {
        "currency": org.settings.get("currency", "INR"),
        "notifications": org.settings.get("notifications", True),
    }
    return {
        **allowed,
        "aliases": org.settings.get("aliases", {}) if user.role == "administrator" else {},
        "risk": org.settings.get("risk", RiskPolicy().model_dump()) if user.role == "administrator" else {},
    }


@router.put("/settings")
def edit_settings(body: Settings, request: Request, user: Actor, db: DB):
    permit(user, ADMIN)
    if set(body.aliases) - set(FIELDS) or any(
        len(items) > 20 or any(len(i) > 120 for i in items) for items in body.aliases.values()
    ):
        raise HTTPException(422, "Mapping aliases exceed the supported limits")
    org = db.get(Organization, user.org_id)
    org.settings = {**org.settings, **body.model_dump()}
    audit(db, user, request, "settings.updated", "organization", org.id)
    db.commit()
    return read_settings(user, db)


@router.get("/notifications")
def notifications(user: Actor, db: DB):
    if not db.get(Organization, user.org_id).settings.get("notifications", True):
        return []
    query = (
        select(Notification, NotificationRead.notification_id)
        .outerjoin(
            NotificationRead,
            (Notification.id == NotificationRead.notification_id) & (NotificationRead.user_id == user.id),
        )
        .where(Notification.org_id == user.org_id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(100)
    )
    return [
        {
            "id": item.id,
            "title": item.title,
            "category": item.category,
            "link": item.link,
            "created_at": item.created_at,
            "read": bool(seen),
        }
        for item, seen in db.execute(query)
    ]


@router.post("/notifications/{notification_id}/read")
def mark_read(notification_id: str, user: Actor, db: DB):
    owned(db, Notification, user, notification_id)
    if not db.get(NotificationRead, (user.id, notification_id)):
        db.add(NotificationRead(user_id=user.id, notification_id=notification_id))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
    return {"ok": True}
