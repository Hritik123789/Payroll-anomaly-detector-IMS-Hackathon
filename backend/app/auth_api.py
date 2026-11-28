import secrets
import time

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update

from .models import LoginSession, Organization, User
from .security import (
    DB,
    DUMMY_HASH,
    PASSWORDS,
    Actor,
    audit,
    check_password,
    create_session,
    digest,
    limit,
    write_tokens,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)


class PasswordChange(BaseModel):
    current: str = Field(max_length=128)
    new: str = Field(min_length=12, max_length=128)


def profile(user, db):
    org = db.get(Organization, user.org_id)
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "organization": {"id": org.id, "name": org.name, "currency": org.settings.get("currency", "INR")},
    }


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: DB):
    email = body.email.strip().lower()
    address = request.client.host if request.client else "local"
    limit(f"login-ip:{address}", 35, 300)
    limit(f"login-account:{digest(email)}", 10, 300)
    user = db.scalar(select(User).where(User.email == email))
    if (
        not check_password(user.password_hash if user else DUMMY_HASH, body.password)
        or not user
        or not user.active
    ):
        if user:
            audit(db, user, request, "auth.login_denied", "user", user.id)
            db.commit()
        raise HTTPException(401, "Email or password is incorrect")
    create_session(db, user, response)
    audit(db, user, request, "auth.login", "user", user.id)
    db.commit()
    return profile(user, db)


@router.post("/refresh")
def refresh(request: Request, response: Response, db: DB):
    supplied = request.cookies.get("pg_refresh")
    if not supplied:
        raise HTTPException(401, "Sign in to continue")
    token_hash = digest(supplied)
    login_session = db.scalar(
        select(LoginSession).where(LoginSession.refresh_hash == token_hash).with_for_update()
    )
    if not login_session or login_session.expires <= time.time():
        raise HTTPException(401, "Your session has expired")
    user = db.get(User, login_session.user_id)
    if not user or not user.active:
        raise HTTPException(401, "Your session has expired")
    token = secrets.token_urlsafe(48)
    updated = db.execute(
        update(LoginSession)
        .where(LoginSession.id == login_session.id, LoginSession.refresh_hash == token_hash)
        .values(refresh_hash=digest(token))
    ).rowcount
    if updated != 1:
        raise HTTPException(401, "Your session has expired")
    db.commit()
    write_tokens(response, login_session, token)
    return profile(user, db)


@router.post("/logout")
def logout(request: Request, response: Response, db: DB):
    supplied = request.cookies.get("pg_refresh")
    if supplied:
        login_session = db.scalar(select(LoginSession).where(LoginSession.refresh_hash == digest(supplied)))
        if login_session:
            user = db.get(User, login_session.user_id)
            if user:
                audit(db, user, request, "auth.logout", "user", user.id)
            db.delete(login_session)
            db.commit()
    response.delete_cookie("pg_access")
    response.delete_cookie("pg_refresh", path="/api/v1/auth")
    return {"ok": True}


@router.get("/me")
def me(user: Actor, db: DB):
    return profile(user, db)


@router.post("/password")
def change_password(body: PasswordChange, request: Request, user: Actor, db: DB):
    limit(f"password:{user.id}", 5, 300)
    if not check_password(user.password_hash, body.current):
        raise HTTPException(400, "The current password is incorrect")
    user.password_hash = PASSWORDS.hash(body.new)
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    audit(db, user, request, "auth.password_changed", "user", user.id)
    db.commit()
    return {"ok": True}
