import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import (
    admin_api,
    ai_api,
    analytics_api,
    auth_api,
    governance_api,
    knowledge,
    payroll_api,
    reports_api,
    rule_api,
)
from .config import DEMO_MODE, MAX_FILE_BYTES, ORIGINS, ROOT
from .database import engine
from .models import uid

app = FastAPI(title="PayGuard AI", version="0.1.0", redoc_url=None)
logger = logging.getLogger("payguard")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH"],
    allow_headers=["Content-Type", "X-PayGuard", "Authorization"],
)


@app.middleware("http")
async def boundaries(request: Request, call_next):
    request.state.request_id = uid()
    is_api = request.url.path.startswith("/api/")
    length = request.headers.get("content-length", "0")
    if is_api and length.isdecimal() and int(length) > MAX_FILE_BYTES + 512_000:
        response = JSONResponse({"detail": "Request body exceeds the configured size limit"}, status_code=413)
    elif (
        is_api
        and request.method in {"POST", "PUT", "PATCH", "DELETE"}
        and request.headers.get("x-payguard") != "1"
    ):
        response = JSONResponse({"detail": "Missing request verification header"}, status_code=403)
    else:
        response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    if is_api:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(ValueError)
async def invalid_value(_request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, exc):
    return JSONResponse(
        {"detail": [{"loc": err["loc"], "msg": err["msg"]} for err in exc.errors()]}, status_code=422
    )


@app.exception_handler(Exception)
async def unknown_error(request, _exc):
    logger.error("Request failed [%s] %s", request.state.request_id, request.url.path.split("/")[3:4])
    return JSONResponse(
        {"detail": "The request could not be completed.", "request_id": request.state.request_id}, status_code=500
    )


for router in (
    auth_api.router,
    payroll_api.router,
    rule_api.router,
    analytics_api.router,
    governance_api.router,
    ai_api.router,
    reports_api.router,
    admin_api.router,
    knowledge.router,
):
    app.include_router(router, prefix="/api/v1")


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "application": "PayGuard AI", "demo": DEMO_MODE}


@app.get("/api/v1/ready")
def ready():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT version_num FROM alembic_version"))
    except Exception as exc:
        raise HTTPException(503, "Database schema is unavailable") from exc
    return {"status": "ready", "database": engine.dialect.name, "demo": DEMO_MODE}


static = ROOT / "frontend" / "dist"
if static.exists():
    app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/") or not (static / "index.html").exists():
        raise HTTPException(404, "Resource is unavailable")
    candidate = (static / Path(path)).resolve()
    if candidate.is_relative_to(static.resolve()) and candidate.is_file():
        return FileResponse(candidate)
    return FileResponse(static / "index.html")
