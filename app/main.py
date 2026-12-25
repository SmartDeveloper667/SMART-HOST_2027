from __future__ import annotations

import os
import html
from urllib.parse import urlsplit
from datetime import datetime
from pathlib import Path

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Boolean, DateTime, Integer, String, create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from starlette.middleware.sessions import SessionMiddleware

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
APP_NAME = os.getenv("APP_NAME", "SMART HOST")
OWNER_LABEL = os.getenv("OWNER_LABEL", "SMART BOY")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
SECRET_KEY = os.getenv("SECRET_KEY", "")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
OWNER_EMAILS = {e.strip().lower() for e in os.getenv("OWNER_EMAILS", "").split(",") if e.strip()}
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./smart_host.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

if ENVIRONMENT == "production" and (not SECRET_KEY or SECRET_KEY == "change-me"):
    raise RuntimeError("Set a strong SECRET_KEY before running in production.")
if not SECRET_KEY:
    SECRET_KEY = "local-development-only-change-this-secret"

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BotProject(Base):
    __tablename__ = "bot_projects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    repository_url: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="waiting_for_runner", nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())


Base.metadata.create_all(engine)

oauth = OAuth()
GOOGLE_ENABLED = bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET"))
GITHUB_ENABLED = bool(os.getenv("GITHUB_CLIENT_ID") and os.getenv("GITHUB_CLIENT_SECRET"))
if GOOGLE_ENABLED:
    oauth.register(
        name="google",
        client_id=os.getenv("GOOGLE_CLIENT_ID"),
        client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )
if GITHUB_ENABLED:
    oauth.register(
        name="github",
        client_id=os.getenv("GITHUB_CLIENT_ID"),
        client_secret=os.getenv("GITHUB_CLIENT_SECRET"),
        access_token_url="https://github.com/login/oauth/access_token",
        authorize_url="https://github.com/login/oauth/authorize",
        api_base_url="https://api.github.com/",
        client_kwargs={"scope": "read:user user:email"},
    )

app = FastAPI(title=APP_NAME, version="0.2.0")
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY, https_only=ENVIRONMENT == "production", same_site="lax")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


def render(template: str, **values: str) -> HTMLResponse:
    page = (BASE_DIR / "templates" / template).read_text(encoding="utf-8")
    for key, value in values.items():
        page = page.replace("{{" + key + "}}", str(value))
    return HTMLResponse(page)


def current_user(request: Request) -> User | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    with SessionLocal() as db:
        return db.get(User, int(user_id))


def require_user(request: Request) -> User:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in first.")
    return user


@app.get("/health")
async def health():
    return {"status": "ok", "service": APP_NAME, "version": "0.2.0"}


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    user = current_user(request)
    if user:
        return RedirectResponse("/owner" if user.is_owner else "/dashboard", status_code=303)
    return render(
        "index.html",
        APP_NAME=APP_NAME,
        OWNER_LABEL=OWNER_LABEL,
        GOOGLE_LOGIN='<a class="oauth google" href="/auth/google"><span class="oauth-icon">G</span> Continue with Google</a>' if GOOGLE_ENABLED else '<div class="oauth disabled">Google login · Add OAuth credentials</div>',
        GITHUB_LOGIN='<a class="oauth github" href="/auth/github"><span class="oauth-icon">⌘</span> Continue with GitHub</a>' if GITHUB_ENABLED else '<div class="oauth disabled">GitHub login · Add OAuth credentials</div>',
    )


@app.get("/login", response_class=HTMLResponse)
async def login(request: Request):
    return await home(request)


@app.get("/auth/{provider}")
async def auth_start(request: Request, provider: str):
    if provider not in ("google", "github") or (provider == "google" and not GOOGLE_ENABLED) or (provider == "github" and not GITHUB_ENABLED):
        raise HTTPException(status_code=503, detail=f"{provider.title()} login is not configured yet.")
    redirect_uri = (
        f"{PUBLIC_BASE_URL}/auth/{provider}/callback"
        if PUBLIC_BASE_URL
        else request.url_for("auth_callback", provider=provider)
    )
    return await oauth.create_client(provider).authorize_redirect(request, redirect_uri)


@app.get("/auth/{provider}/callback", name="auth_callback")
async def auth_callback(request: Request, provider: str):
    if provider not in ("google", "github") or (provider == "google" and not GOOGLE_ENABLED) or (provider == "github" and not GITHUB_ENABLED):
        raise HTTPException(status_code=404, detail="Unknown login provider.")
    client = oauth.create_client(provider)
    try:
        token = await client.authorize_access_token(request)
    except OAuthError:
        return RedirectResponse("/?error=oauth", status_code=303)

    if provider == "google":
        profile = token.get("userinfo")
        if not profile:
            response = await client.get("https://openidconnect.googleapis.com/v1/userinfo", token=token)
            profile = response.json()
        provider_id = str(profile.get("sub", ""))
        email = (profile.get("email") or "").lower()
        verified = bool(profile.get("email_verified"))
        name = profile.get("name") or email.split("@")[0]
        avatar = profile.get("picture")
    else:
        response = await client.get("user", token=token)
        profile = response.json()
        provider_id = str(profile.get("id", ""))
        email = (profile.get("email") or "").lower()
        if not email:
            emails_response = await client.get("user/emails", token=token)
            emails = emails_response.json()
            primary = next((item for item in emails if item.get("primary") and item.get("verified")), None)
            email = (primary or {}).get("email", "").lower()
        verified = bool(email)
        name = profile.get("name") or profile.get("login") or email.split("@")[0]
        avatar = profile.get("avatar_url")

    if not provider_id or not email or not verified:
        return render("login_error.html", APP_NAME=APP_NAME, ERROR="A verified email address is required. Check your provider account settings and try again.")

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.provider == provider, User.provider_id == provider_id))
        if user is None:
            user = User(provider=provider, provider_id=provider_id, email=email, name=name, avatar_url=avatar)
            db.add(user)
        user.email = email
        user.name = name
        user.avatar_url = avatar
        user.is_owner = email in OWNER_EMAILS
        db.commit()
        db.refresh(user)
        request.session.clear()
        request.session["user_id"] = user.id
        request.session["csrf_hint"] = os.urandom(16).hex()
        destination = "/owner" if user.is_owner else "/dashboard"
    return RedirectResponse(destination, status_code=303)


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    user = require_user(request)
    with SessionLocal() as db:
        projects = db.scalars(select(BotProject).where(BotProject.user_id == user.id).order_by(BotProject.created_at.desc())).all()
    project_rows = "".join(
        f'<article class="project-card"><div><b>{html.escape(p.name)}</b><small>{html.escape(p.repository_url)}</small></div><span class="status">{ "Waiting for runner" if p.status == "waiting_for_runner" else html.escape(p.status) }</span><form method="post" action="/bots/{p.id}/delete"><input type="hidden" name="csrf_token" value="{html.escape(request.session.get("csrf_hint", ""))}"><button class="danger" type="submit">Delete</button></form></article>'
        for p in projects
    ) or '<div class="empty"><div class="empty-icon">⌘</div><h3>No bot projects yet</h3><p>Create a project below. Running bots will be enabled when the isolated runner is connected.</p></div>'
    notice = request.query_params.get("created") and "Project saved successfully." or request.query_params.get("deleted") and "Project deleted successfully." or ""
    flash_message = '<div class="flash">' + html.escape(notice) + '</div>' if notice else ""
    return render("dashboard.html", APP_NAME=APP_NAME, OWNER_LABEL=OWNER_LABEL, USER_NAME=html.escape(user.name), USER_EMAIL=html.escape(user.email), PROVIDER=html.escape(user.provider.title()), AVATAR=user.avatar_url or "", PROJECT_COUNT=str(len(projects)), PROJECT_ROWS=project_rows, CSRF_TOKEN=html.escape(request.session.get("csrf_hint", "")), FLASH_MESSAGE=flash_message)


@app.post("/bots/create")
async def create_bot_project(request: Request):
    user = require_user(request)
    form = await request.form()
    if not form.get("csrf_token") or form.get("csrf_token") != request.session.get("csrf_hint"):
        raise HTTPException(status_code=403, detail="Invalid form session. Refresh and try again.")
    name = str(form.get("name", "")).strip()
    repository_url = str(form.get("repository_url", "")).strip()
    if not name or len(name) > 80:
        raise HTTPException(status_code=400, detail="Project name must be between 1 and 80 characters.")
    parsed = urlsplit(repository_url)
    repo_parts = [part for part in parsed.path.strip("/").split("/") if part]
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != "github.com"
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or len(repo_parts) != 2
        or any(part in (".", "..") for part in repo_parts)
        or len(repository_url) > 500
    ):
        raise HTTPException(status_code=400, detail="Enter a valid GitHub repository URL in https://github.com/owner/repository format.")
    with SessionLocal() as db:
        db.add(BotProject(user_id=user.id, name=name, repository_url=repository_url, status="waiting_for_runner"))
        db.commit()
    return RedirectResponse("/dashboard?created=1", status_code=303)


@app.post("/bots/{project_id}/delete")
async def delete_bot_project(request: Request, project_id: int):
    user = require_user(request)
    form = await request.form()
    if not form.get("csrf_token") or form.get("csrf_token") != request.session.get("csrf_hint"):
        raise HTTPException(status_code=403, detail="Invalid form session. Refresh and try again.")
    with SessionLocal() as db:
        project = db.get(BotProject, project_id)
        if project is None or project.user_id != user.id:
            raise HTTPException(status_code=404, detail="Bot project not found.")
        db.delete(project)
        db.commit()
    return RedirectResponse("/dashboard?deleted=1", status_code=303)


@app.get("/owner", response_class=HTMLResponse)
async def owner_dashboard(request: Request):
    user = require_user(request)
    if not user.is_owner:
        return RedirectResponse("/dashboard", status_code=303)
    with SessionLocal() as db:
        users_count = db.scalar(select(func.count()).select_from(User)) or 0
        recent_users = db.scalars(select(User).order_by(User.created_at.desc()).limit(12)).all()
        projects_count = db.scalar(select(func.count()).select_from(BotProject)) or 0
        waiting_count = db.scalar(select(func.count()).select_from(BotProject).where(BotProject.status == "waiting_for_runner")) or 0
        recent_projects = db.scalars(select(BotProject).order_by(BotProject.created_at.desc()).limit(20)).all()
    project_rows = "".join(
        f'<tr><td>{html.escape(p.name)}</td><td>{html.escape(p.repository_url)}</td><td>{p.user_id}</td><td>Waiting for runner</td></tr>'
        for p in recent_projects
    ) or '<tr><td colspan="4">No bot projects submitted yet.</td></tr>'
    rows = "".join(
        f"<tr><td>{html.escape(u.name)}</td><td>{html.escape(u.email)}</td><td>{html.escape(u.provider.title())}</td><td>{'Owner' if u.is_owner else 'User'}</td></tr>"
        for u in recent_users
    ) or '<tr><td colspan="4">No accounts yet.</td></tr>'
    return render("owner.html", APP_NAME=APP_NAME, OWNER_LABEL=OWNER_LABEL, USER_NAME=html.escape(user.name), USERS_COUNT=str(users_count), PROJECTS_COUNT=str(projects_count), WAITING_COUNT=str(waiting_count), PROJECT_ROWS=project_rows, USER_ROWS=rows, CSRF_TOKEN=html.escape(request.session.get("csrf_hint", "")))


@app.post("/logout")
async def logout(request: Request):
    user = require_user(request)
    form = await request.form()
    token = str(form.get("csrf_token", ""))
    expected = str(request.session.get("csrf_hint", ""))
    if not token or not expected or not __import__("hmac").compare_digest(token, expected):
        raise HTTPException(status_code=403, detail="Your session expired. Refresh the page and try again.")
    request.session.clear()
    return RedirectResponse("/", status_code=303)
