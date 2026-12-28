"""Passwordless, browser-scoped entry for the single-worker Vercel Sandbox."""
import hashlib
import hmac
import os
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.errors import ApiError
from app.database.session import session_scope
from app.main import app as backend, lifespan
from app.services import public_access as access

secret = os.environ["RF_SESSION_KEY"].encode()
if len(secret) != 64 or not os.environ.get("GEMINI_API_KEY") or not access.enabled():
    raise RuntimeError("Public access controls and server credentials required")
expires = int(os.environ["RF_EXPIRES"])
origin = os.environ["RF_ORIGIN"]
cookie = "__Host-rf"
used = {}


@asynccontextmanager
async def startup(app):
    async with lifespan(app):
        access.init()
        yield


app = FastAPI(lifespan=startup, docs_url=None, redoc_url=None, openapi_url=None)


def sign(text):
    return hmac.new(secret, text.encode(), hashlib.sha256).hexdigest()


def valid(value, purpose, lifetime):
    if not re.fullmatch(r"\d{10}\.[a-f0-9]{32}\.[a-f0-9]{64}\.[a-f0-9]{64}\.[a-f0-9]{64}", value):
        return False
    body, sig = value.rsplit(".", 1)
    return (-5 < time.time() - int(body[:10]) < lifetime
            and hmac.compare_digest(sign(purpose + ":" + body), sig))


def error(code, msg, status):
    return JSONResponse({"error": {"code": code, "message": msg, "details": None}}, status,
                        headers={"Cache-Control": "no-store"})


def authorize(path, owner, upload):
    if path in ("/api/v1/health", "/api/v1/projects"):
        return
    match = re.fullmatch(r"/api/v1/(projects|runs)/([a-z]+-[a-f0-9]{12})(?:/[a-z]+)?", path)
    if not match or not access.owns(owner, *match.groups()):
        raise ApiError(404, "NOT_FOUND", "This item is unavailable in this workspace.")
    if upload:
        with session_scope() as db:
            access.limit(db, "uploads", 10, 100)


@app.middleware("http")
async def protect(request: Request, call_next):
    path = request.scope["path"].rstrip("/") or "/"
    if path == "/_ready":
        return PlainTextResponse(sign("ready"), headers={"Cache-Control": "no-store"})
    session = request.cookies.get(cookie, "")
    if path == "/_enter":
        if request.headers.get("origin") != origin:
            return error("ACCESS_DENIED", "Open the original ReproForge link.", 403)
    elif not valid(session, "session", 2700):
        if path == "/":
            return RedirectResponse(origin + "/", 303)
        return error("SESSION_REQUIRED", "Reopen the original ReproForge link to refresh your session.", 401)
    token = None
    if path not in ("/", "/favicon.svg", "/_enter") and not path.startswith("/assets/"):
        writing = request.method not in ("GET", "HEAD")
        if writing:
            if request.headers.get("sec-fetch-site") != "same-origin":
                return error("ACCESS_DENIED", "Cross-site request denied.", 403)
            if expires and expires - time.time() < 630 and path.endswith(("/runs", "/resume")):
                return error("SESSION_ENDING", "Session ending soon. Reopen the original link after it stops.", 409)
            if request.method == "POST":
                size = request.headers.get("content-length", "0")
                limit = 26*1024*1024 if path.endswith("/paper") else 5*1024*1024 if path.endswith("/dataset") else 32768
                if not re.fullmatch(r"\d{1,9}", size) or int(size) > limit or "transfer-encoding" in request.headers:
                    return error("TOO_LARGE", "Use a smaller upload with a known size.", 413)
        owner, network = session.split(".")[2:4]
        token = access.visitor.set((owner, network))
    try:
        if token is not None:
            await run_in_threadpool(authorize, path, owner, writing and path.endswith(("/paper", "/dataset")))
        response = await call_next(request)
    except ApiError as exc:
        return error(exc.code, exc.message, exc.status)
    finally:
        if token is not None:
            access.visitor.reset(token)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.post("/_enter")
async def enter(request: Request):
    if (request.headers.get("content-type") != "application/x-www-form-urlencoded"
            or not re.fullmatch(r"[1-9]\d{0,2}", request.headers.get("content-length", ""))):
        return PlainTextResponse("Invalid request", 400)
    ticket = (await request.form()).get("ticket", "")
    if not valid(ticket, "enter", 90) or ticket in used:
        return PlainTextResponse("Expired access. Reopen the original ReproForge link.", 401)
    now = time.time()
    for key in list(used):
        if used[key] < now:
            del used[key]
    used[ticket] = now + 100
    body = ticket.rsplit(".", 1)[0]
    response = RedirectResponse("/", 303)
    response.set_cookie(cookie, body + "." + sign("session:" + body), secure=True, httponly=True,
                        samesite="lax", max_age=2700, path="/")
    return response


@app.get("/")
async def index():
    return FileResponse(Path("dist/index.html"))


app.mount("/assets", StaticFiles(directory="dist/assets"))


@app.get("/favicon.svg")
async def favicon():
    return FileResponse(Path("dist/favicon.svg"))


app.mount("/", backend)
