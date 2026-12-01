"""Runtime settings, all read from environment variables (12-factor style)."""

import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./registerme.db")
REDIS_URL = os.getenv("REDIS_URL", "")
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "0"))
BCRYPT_ROUNDS = int(os.getenv("BCRYPT_ROUNDS", "12"))
USERS_CACHE_SECONDS = int(os.getenv("USERS_CACHE_SECONDS", "5"))
APP_VERSION = os.getenv("APP_VERSION", "dev")
