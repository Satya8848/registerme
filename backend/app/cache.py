"""Optional Redis helpers: per-IP rate limiting and a short cache for the user list.

When REDIS_URL is empty (tests, quick local runs) every helper is a no-op.
"""

import json
import logging

import redis

from app.config import RATE_LIMIT_PER_MINUTE, REDIS_URL, USERS_CACHE_SECONDS

log = logging.getLogger(__name__)
USERS_KEY = "registerme:users"

_client = redis.Redis.from_url(REDIS_URL, socket_timeout=1) if REDIS_URL else None


def is_rate_limited(client_ip: str) -> bool:
    if not _client or RATE_LIMIT_PER_MINUTE <= 0:
        return False
    key = f"registerme:rate:{client_ip}"
    try:
        count = _client.incr(key)
        if count == 1:
            _client.expire(key, 60)
        return count > RATE_LIMIT_PER_MINUTE
    except redis.RedisError as exc:
        log.warning("rate limit check skipped, redis error: %s", exc)
        return False


def get_cached_users() -> dict | None:
    if not _client:
        return None
    try:
        raw = _client.get(USERS_KEY)
        return json.loads(raw) if raw else None
    except redis.RedisError:
        return None


def set_cached_users(payload: dict) -> None:
    if not _client:
        return
    try:
        _client.setex(USERS_KEY, USERS_CACHE_SECONDS, json.dumps(payload, default=str))
    except redis.RedisError:
        pass


def clear_cached_users() -> None:
    if not _client:
        return
    try:
        _client.delete(USERS_KEY)
    except redis.RedisError:
        pass


def redis_is_up() -> bool | None:
    if not _client:
        return None
    try:
        return bool(_client.ping())
    except redis.RedisError:
        return False
