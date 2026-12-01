"""Opt-in HTTPS production settings. Local settings.py remains unchanged."""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403


def _boolean(name, default=False):
    value = os.environ.get(name, str(default)).strip().lower()
    if value not in {"true", "false", "1", "0", "yes", "no"}:
        raise ImproperlyConfigured(f"{name} must be true or false.")
    return value in {"true", "1", "yes"}


def _absolute_path(name, default):
    raw = os.environ.get(name, "").strip()
    value = Path(raw if raw else str(default))
    if not value.is_absolute():
        raise ImproperlyConfigured(f"{name} must be an absolute path.")
    return value


def _integer(name, default):
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except ValueError:
        raise ImproperlyConfigured(f"{name} must be an integer.")


DEBUG = False
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if (len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5
        or SECRET_KEY.startswith("django-insecure-")):
    raise ImproperlyConfigured(
        "Production requires DJANGO_SECRET_KEY: at least 50 characters, "
        "at least 5 distinct characters, and no django-insecure- prefix."
    )

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",")
    if host.strip()
]
if not ALLOWED_HOSTS or any(
    "*" in host or "://" in host or "/" in host or host.startswith(".")
    or any(character.isspace() for character in host)
    for host in ALLOWED_HOSTS
):
    raise ImproperlyConfigured(
        "DJANGO_ALLOWED_HOSTS must contain explicit comma-separated hostnames "
        "or IP addresses, without schemes, paths, or wildcard domains."
    )

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
if any(not origin.startswith("https://") for origin in CSRF_TRUSTED_ORIGINS):
    raise ImproperlyConfigured(
        "DJANGO_CSRF_TRUSTED_ORIGINS must contain comma-separated https:// origins."
    )

# Keep cookie domains None so deadletter.info and spacemarches.space maintain independent sessions
SESSION_COOKIE_DOMAIN = None
CSRF_COOKIE_DOMAIN = None
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_CONTENT_TYPE_NOSNIFF = True

# Opt in only when a trusted proxy overwrites this header and direct backend
# access is blocked. Never trust an arbitrary client's forwarded headers.
SECURE_PROXY_SSL_HEADER = (
    ("HTTP_X_FORWARDED_PROTO", "https")
    if _boolean("DJANGO_TRUST_PROXY_HTTPS") else None
)
USE_X_FORWARDED_HOST = False

# HTTP Strict Transport Security (HSTS)
# Default to 31536000 seconds (1 year) for production SSL.
SECURE_HSTS_SECONDS = _integer("DJANGO_SECURE_HSTS_SECONDS", 31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = _boolean("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", True)
SECURE_HSTS_PRELOAD = _boolean("DJANGO_SECURE_HSTS_PRELOAD", False)

SILENCED_SYSTEM_CHECKS = []
if not SECURE_HSTS_PRELOAD:
    SILENCED_SYSTEM_CHECKS.append("security.W021")

STATIC_ROOT = _absolute_path("DJANGO_STATIC_ROOT", BASE_DIR / "staticfiles")
MEDIA_ROOT = _absolute_path("DJANGO_MEDIA_ROOT", BASE_DIR / "media")

db_engine = os.environ.get("DJANGO_DB_ENGINE", "django.db.backends.sqlite3").strip()
if db_engine == "django.db.backends.mysql":
    db_name = os.environ.get("DJANGO_DB_NAME", "").strip()
    db_user = os.environ.get("DJANGO_DB_USER", "").strip()
    db_password = os.environ.get("DJANGO_DB_PASSWORD", "")
    if not db_name or not db_user or not db_password:
        raise ImproperlyConfigured(
            "MySQL/MariaDB requires DJANGO_DB_NAME, DJANGO_DB_USER, and DJANGO_DB_PASSWORD."
        )
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": db_name,
            "USER": db_user,
            "PASSWORD": db_password,
            "HOST": os.environ.get("DJANGO_DB_HOST", "127.0.0.1").strip(),
            "PORT": str(_integer("DJANGO_DB_PORT", 3306)),
            "OPTIONS": {
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }
elif db_engine == "django.db.backends.sqlite3":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": _absolute_path("DJANGO_DB_PATH", BASE_DIR / "db.sqlite3"),
        }
    }
else:
    raise ImproperlyConfigured(
        "DJANGO_DB_ENGINE must be django.db.backends.mysql or django.db.backends.sqlite3."
    )

redis_url = os.environ.get("DJANGO_REDIS_URL", "").strip()
if redis_url:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": redis_url,
        }
    }

EMAIL_BACKEND = os.environ.get(
    "DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
).strip()
# A relay outage logs and continues rather than raising into a login POST; see
# deadletter_mailproject/mail_backends.py.
if EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend":
    EMAIL_BACKEND = "deadletter_mailproject.mail_backends.ResilientSMTPBackend"
EMAIL_HOST = os.environ.get("DJANGO_EMAIL_HOST", "localhost").strip()
EMAIL_PORT = _integer("DJANGO_EMAIL_PORT", 25)
EMAIL_HOST_USER = os.environ.get("DJANGO_EMAIL_HOST_USER", "").strip()
EMAIL_HOST_PASSWORD = os.environ.get("DJANGO_EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = _boolean("DJANGO_EMAIL_USE_TLS", False)
EMAIL_USE_SSL = _boolean("DJANGO_EMAIL_USE_SSL", False)
EMAIL_TIMEOUT = _integer("DJANGO_EMAIL_TIMEOUT", 10)
DEFAULT_FROM_EMAIL = os.environ.get(
    "DJANGO_DEFAULT_FROM_EMAIL", "Deadletter Mail <noreply@deadletter.info>"
).strip()

OAUTH2_PROVIDER = {
    **OAUTH2_PROVIDER,  # noqa: F405
    "ALLOWED_REDIRECT_URI_SCHEMES": ["https"],
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}