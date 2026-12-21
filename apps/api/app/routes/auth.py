"""Auth endpoints + the middleware that protects every other /api route (ADR 0005)."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth, config
from ..db import SessionLocal, get_session
from ..models import User
from ..schemas import AuthStatusOut

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
PUBLIC = {"/api/v1/health", "/api/v1/auth/status", "/api/v1/auth/setup", "/api/v1/auth/login"}
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class Credentials(BaseModel):
    username: str
    password: str


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


def _set_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(auth.COOKIE, token, max_age=config.SESSION_DAYS * 86400, httponly=True,
                    samesite="strict", secure=config.COOKIE_SECURE, path="/")


def _client(request: Request) -> str:
    return request.client.host if request.client else "?"


def _origin_ok(request: Request) -> bool:
    """Reject cross-site state changes: Origin (if sent) must be this host."""
    origin = request.headers.get("origin")
    if not origin:
        return True
    host = request.headers.get("host", "")
    return origin.split("://", 1)[-1] == host


async def auth_middleware(request: Request, call_next):
    path = request.url.path
    if not path.startswith("/api/"):
        return await call_next(request)  # the built UI itself is public; it shows the login page
    if request.method in UNSAFE and not _origin_ok(request):
        return JSONResponse({"detail": "cross-site request refused"}, status_code=403)
    if config.AUTH_DISABLED or path in PUBLIC:
        return await call_next(request)
    with SessionLocal() as db:
        user = auth.session_user(db, request.cookies.get(auth.COOKIE))
    if user is None:
        return JSONResponse({"detail": "login required"}, status_code=401)
    request.state.username = user.username
    return await call_next(request)


@router.get("/status", response_model=AuthStatusOut)
def status(request: Request, db: Session = Depends(get_session)):
    """What the UI should show: setup form, login form, or the app."""
    user = auth.session_user(db, request.cookies.get(auth.COOKIE))
    return {"auth_disabled": config.AUTH_DISABLED, "setup_required": auth.user_count(db) == 0,
            "user": {"username": user.username} if user else None}


@router.post("/setup")
def setup(body: Credentials, response: Response, db: Session = Depends(get_session)):
    """Create the first account. Refused once any account exists."""
    if auth.user_count(db) > 0:
        raise HTTPException(409, "already set up; log in instead")
    try:
        user = auth.create_user(db, body.username, body.password)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    _set_cookie(response, auth.start_session(db, user))
    db.commit()
    return {"username": user.username}


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_session)):
    username, client = body.username.strip().lower(), _client(request)
    if auth.throttle.blocked(username, client):
        raise HTTPException(429, "too many failed logins; wait 15 minutes")
    user = db.scalar(select(User).where(User.username == username))
    if user is None or not auth.verify_password(body.password, user.password_hash):
        auth.throttle.failed(username, client)
        raise HTTPException(401, "wrong username or password")
    auth.throttle.reset(username, client)
    _set_cookie(response, auth.start_session(db, user))
    db.commit()
    return {"username": user.username}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_session)):
    auth.end_session(db, request.cookies.get(auth.COOKIE))
    db.commit()
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}


@router.post("/password")
def change_password(body: PasswordChange, request: Request, response: Response, db: Session = Depends(get_session)):
    """Change your password; all your sessions end and you get a fresh one."""
    user = auth.session_user(db, request.cookies.get(auth.COOKIE))
    if user is None:
        raise HTTPException(401, "login required")
    if not auth.verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "current password is wrong")
    try:
        auth.set_password(db, user, body.new_password)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    _set_cookie(response, auth.start_session(db, user))
    db.commit()
    return {"ok": True}
