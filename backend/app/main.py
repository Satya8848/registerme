"""RegisterMe API: user registration backed by PostgreSQL and Redis."""

import logging
import socket
from contextlib import asynccontextmanager
from typing import Annotated

import bcrypt
from fastapi import Depends, FastAPI, HTTPException, Request, status
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import cache
from app.config import APP_VERSION, BCRYPT_ROUNDS
from app.db import Base, database_is_up, engine, get_session, wait_for_database
from app.models import User
from app.schemas import RegisterRequest, UserList, UserOut

DbSession = Annotated[Session, Depends(get_session)]

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    wait_for_database()
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="RegisterMe API", version=APP_VERSION, lifespan=lifespan)
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.get("/health")
def health():
    """Liveness: the process is up. Kept cheap on purpose."""
    return {"status": "ok", "version": APP_VERSION, "pod": socket.gethostname()}


@app.get("/ready")
def ready():
    """Readiness: only take traffic when the database answers."""
    if not database_is_up():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "database unavailable")
    return {"status": "ready", "redis": cache.redis_is_up()}


@app.post("/api/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, session: DbSession):
    client_ip = request.client.host if request.client else "unknown"
    if cache.is_rate_limited(client_ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many registrations, try again in a minute")

    password_hash = bcrypt.hashpw(payload.password.encode(), bcrypt.gensalt(BCRYPT_ROUNDS)).decode()
    user = User(name=payload.name, email=payload.email.lower(), password_hash=password_hash)
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "this email is already registered") from None

    cache.clear_cached_users()
    return user


@app.get("/api/users", response_model=UserList)
def list_users(session: DbSession):
    cached = cache.get_cached_users()
    if cached:
        return cached

    total = session.scalar(select(func.count(User.id))) or 0
    recent = session.scalars(select(User).order_by(User.id.desc()).limit(20)).all()
    payload = UserList(total=total, users=[UserOut.model_validate(u) for u in recent]).model_dump()
    cache.set_cached_users(payload)
    return payload


@app.get("/api/info")
def info():
    """Shows which pod answered: handy for watching load balancing and rollouts."""
    return {"version": APP_VERSION, "pod": socket.gethostname()}
