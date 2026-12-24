from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import logging
import re

import jwt
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from pymongo.errors import PyMongoError
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import config, services
from .core import generate_code, hash_password, valid_alias, valid_url, verify_password
from .database import Base, Link, User, engine, get_db

log = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    services.init_indexes()
    yield
    engine.dispose()
    services.redis.close()
    services.mongo.close()


app = FastAPI(title="LinkPulse API", version="1.0.0", lifespan=lifespan)


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class NewLink(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    alias: str | None = Field(default=None, max_length=32)


def make_token(user):
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user.id), "iat": now, "exp": now + timedelta(hours=config.TOKEN_HOURS)},
        config.JWT_SECRET, algorithm="HS256",
    )


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db: Session = Depends(get_db)):
    unauthorized = HTTPException(401, "Please sign in again", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise unauthorized
    try:
        payload = jwt.decode(credentials.credentials, config.JWT_SECRET,
                             algorithms=["HS256"], options={"require": ["exp", "sub"]})
        user = db.get(User, int(payload["sub"]))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise unauthorized
    if user is None:
        raise unauthorized
    return user


def out_link(link):
    return {"id": link.id, "code": link.code, "url": link.target_url,
            "created_at": link.created_at.isoformat()}


def auth_response(user):
    return {"access_token": make_token(user), "token_type": "bearer", "email": user.email}


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    status = {}
    for name, check in (
        ("postgres", lambda: db.execute(text("SELECT 1"))),
        ("redis", services.redis.ping),
        ("mongodb", lambda: services.mongo.admin.command("ping")),
    ):
        try:
            check()
            status[name] = "up"
        except Exception:
            status[name] = "down"
    ok = all(value == "up" for value in status.values())
    return JSONResponse({"status": "ok" if ok else "degraded", "services": status},
                        status_code=200 if ok else 503)


@app.post("/api/auth/register", status_code=201)
def register(data: Credentials, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "Enter a valid email address")
    user = User(email=email, password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email is already registered")
    return auth_response(user)


@app.post("/api/auth/login")
def login(data: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.strip().lower()))
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return auth_response(user)


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return {"email": user.email}


@app.post("/api/links", status_code=201)
def create_link(data: NewLink, user: User = Depends(current_user), db: Session = Depends(get_db)):
    url = data.url.strip()
    if not valid_url(url):
        raise HTTPException(422, "Enter a valid HTTP or HTTPS destination URL")
    if data.alias is not None and not valid_alias(data.alias):
        raise HTTPException(422, "Alias needs 3–32 letters, numbers, underscores or hyphens")
    if not services.allow_create(user.id):
        raise HTTPException(429, "Too many new links. Try again in a minute.")
    for _ in range(5):
        code = data.alias or generate_code()
        link = Link(owner_id=user.id, code=code, target_url=url)
        db.add(link)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if data.alias:
                raise HTTPException(409, "Custom alias is already taken")
            continue
        services.cache_set(code, {"url": url, "id": link.id, "owner_id": user.id})
        return out_link(link)
    raise HTTPException(503, "Could not create a unique code. Please retry.")


@app.get("/api/links")
def list_links(user: User = Depends(current_user), db: Session = Depends(get_db)):
    links = db.scalars(select(Link).where(Link.owner_id == user.id).order_by(Link.created_at.desc(), Link.id.desc()))
    return [out_link(link) for link in links]


@app.delete("/api/links/{link_id}", status_code=204)
def delete_link(link_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    link = db.scalar(select(Link).where(Link.id == link_id, Link.owner_id == user.id))
    if link is None:
        raise HTTPException(404, "Link not found")
    code = link.code
    db.delete(link)
    db.commit()
    services.invalidate(code)
    return Response(status_code=204)


@app.get("/r/{code}")
def redirect(code: str, request: Request, background_tasks: BackgroundTasks,
             db: Session = Depends(get_db)):
    if not valid_alias(code):
        raise HTTPException(404, "Short link not found")
    mapping = services.cache_get(code)
    cache_status = "HIT"
    if mapping is None:
        cache_status = "MISS"
        link = db.scalar(select(Link).where(Link.code == code))
        if link is None:
            raise HTTPException(404, "Short link not found")
        mapping = {"url": link.target_url, "id": link.id, "owner_id": link.owner_id}
        services.cache_set(code, mapping)
    background_tasks.add_task(services.record_click, code, mapping["id"], mapping["owner_id"],
                              request.headers.get("user-agent", ""))
    return RedirectResponse(mapping["url"], status_code=302,
                            headers={"X-Cache": cache_status, "Cache-Control": "no-store"},
                            background=background_tasks)


@app.get("/api/analytics")
def analytics(user: User = Depends(current_user)):
    match = {"owner_id": user.id}
    midnight = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start = midnight - timedelta(days=6)
    try:
        per_link = list(services.events.aggregate([
            {"$match": match}, {"$group": {"_id": "$link_id", "count": {"$sum": 1}}},
        ]))
        daily = list(services.events.aggregate([
            {"$match": {**match, "timestamp": {"$gte": start}}},
            {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$timestamp"}},
                        "count": {"$sum": 1}}},
        ]))
        recent = list(services.events.find(match).sort("timestamp", -1).limit(8))
    except PyMongoError:
        raise HTTPException(503, "Click analytics are temporarily unavailable")
    by_day = {row["_id"]: row["count"] for row in daily}
    days = [(start + timedelta(days=i)).date().isoformat() for i in range(7)]
    return {
        "total_clicks": sum(row["count"] for row in per_link),
        "per_link": {str(row["_id"]): row["count"] for row in per_link},
        "daily": [{"date": day, "count": by_day.get(day, 0)} for day in days],
        "recent": [{"code": e["code"], "browser": e["browser"],
                    "timestamp": e["timestamp"].isoformat()} for e in recent],
    }
