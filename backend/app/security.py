import hashlib
import secrets
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import JWT_SECRET, SECURE_COOKIE
from .database import get_db
from .models import Audit, LoginSession, Notification, User, uid

PASSWORDS = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DUMMY_HASH = PASSWORDS.hash(secrets.token_urlsafe(32))
ACCESS_SECONDS = 900
REFRESH_SECONDS = 7 * 24 * 3600
READ = {"administrator", "manager", "analyst", "auditor", "approver"}
PROCESS = {"administrator", "manager", "analyst"}
GOVERN = {"administrator", "manager"}
REVIEW = {"administrator", "approver"}
ADMIN = {"administrator"}
_attempts = defaultdict(deque)
_guard = Lock()
DB = Annotated[Session, Depends(get_db)]


def limit(key: str, count: int, seconds: int) -> None:
    clock = time.monotonic()
    with _guard:
        if len(_attempts) >= 10000 and key not in _attempts:
            for old_key, old in list(_attempts.items()):
                if not old or old[-1] < clock - 900:
                    _attempts.pop(old_key, None)
            if len(_attempts) >= 10000:
                raise HTTPException(429, "Too many requests. Try again shortly.")
        queue = _attempts[key]
        while queue and queue[0] <= clock - seconds:
            queue.popleft()
        if len(queue) >= count:
            raise HTTPException(429, "Too many requests. Try again shortly.")
        queue.append(clock)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_password(encoded: str, password: str) -> bool:
    try:
        return PASSWORDS.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def write_tokens(response: Response, session: LoginSession, refresh: str):
    access = jwt.encode(
        {
            "sub": session.user_id,
            "sid": session.id,
            "iat": int(time.time()),
            "exp": int(time.time()) + ACCESS_SECONDS,
            "aud": "payguard-api",
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    response.set_cookie(
        "pg_access", access, max_age=ACCESS_SECONDS, httponly=True, secure=SECURE_COOKIE, samesite="strict"
    )
    response.set_cookie(
        "pg_refresh",
        refresh,
        max_age=REFRESH_SECONDS,
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="strict",
        path="/api/v1/auth",
    )


def create_session(db: Session, user: User, response: Response):
    refresh = secrets.token_urlsafe(48)
    login = LoginSession(
        id=uid(),
        user_id=user.id,
        org_id=user.org_id,
        refresh_hash=digest(refresh),
        expires=int(time.time()) + REFRESH_SECONDS,
    )
    db.add(login)
    write_tokens(response, login, refresh)


def actor(request: Request, db: DB) -> User:
    token = request.cookies.get("pg_access", "")
    if request.headers.get("authorization", "").startswith("Bearer "):
        token = request.headers["authorization"][7:]
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=["HS256"],
            audience="payguard-api",
            options={"require": ["sub", "sid", "exp"]},
        )
    except jwt.InvalidTokenError as exc:
        raise HTTPException(401, "Sign in to continue") from exc
    user = db.get(User, payload["sub"])
    login = db.get(LoginSession, payload["sid"])
    if not user or not user.active or not login or login.user_id != user.id or login.expires <= time.time():
        raise HTTPException(401, "Your session has expired")
    request.state.user = user.id
    return user


Actor = Annotated[User, Depends(actor)]


def permit(user: User, roles: set[str]):
    if user.role not in roles:
        raise HTTPException(403, "Your role cannot perform this action")


def owned(db: Session, model, user: User, resource_id: str, lock=False):
    query = select(model).where(model.org_id == user.org_id, model.id == resource_id)
    if lock:
        query = query.with_for_update()
    instance = db.scalar(query)
    if instance is None:
        raise HTTPException(404, "Resource is unavailable")
    return instance


def audit(db, user, request, action, resource, resource_id, **details):
    db.add(
        Audit(
            org_id=user.org_id,
            actor=user.id,
            action=action,
            resource=resource,
            resource_id=str(resource_id),
            details=details,
            request_id=request.state.request_id,
        )
    )


def notice(db, org_id, title, category, link):
    db.add(Notification(org_id=org_id, title=title, category=category, link=link))
