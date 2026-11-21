import os
from datetime import timedelta


class Config:
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "postgresql+psycopg2://teamnotes:teamnotes@localhost:5432/teamnotes"
    )
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-insecure-key-change-me-in-production")
    TOKEN_TTL = timedelta(hours=int(os.environ.get("TOKEN_TTL_HOURS", "8")))
    # werkzeug default is scrypt; tests override with a cheap method for speed.
    PASSWORD_HASH_METHOD = os.environ.get("PASSWORD_HASH_METHOD", "scrypt")
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024  # request body cap
    NOTE_CONTENT_MAX = 1_000_000          # characters
    PAGE_MAX = 100


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL", "sqlite://")
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SECRET_KEY = "test-secret-key-that-is-at-least-32-bytes"
    PASSWORD_HASH_METHOD = "pbkdf2:sha256:1000"
