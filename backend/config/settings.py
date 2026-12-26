"""Unified Django settings for ResolveIQ (AI Customer Support & Resolution Platform).

All runtime options are driven by environment variables (loaded from backend/.env),
allowing seamless switching between SQLite/MySQL, mock/OpenAI/Groq/Ollama/Anthropic LLMs,
and offline hash-IDF or OpenAI semantic embeddings.
"""
import os
import sys
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parent.parent
if load_dotenv:
    load_dotenv(BASE_DIR / ".env")


def env(name, default=""):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return env(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_int(name, default):
    try:
        return int(env(name, str(default)))
    except ValueError:
        return default


def env_float(name, default):
    try:
        return float(env(name, str(default)))
    except ValueError:
        return default


TESTING = "test" in sys.argv

# --------------------------------------------------------------------------- Core
DEBUG = env_bool("DJANGO_DEBUG", env_bool("DEBUG", True))
SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me")
if not DEBUG and SECRET_KEY == "dev-only-insecure-key-change-me":
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY when DJANGO_DEBUG is off.")

ALLOWED_HOSTS = [
    h.strip()
    for h in env("DJANGO_ALLOWED_HOSTS", env("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")).split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "store",
    "support",
    "agent",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ----------------------------------------------------------------------- Database
if env("DB_ENGINE", "sqlite").lower() == "mysql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": env("DB_NAME", "resolveiq"),
            "USER": env("DB_USER", "root"),
            "PASSWORD": env("DB_PASSWORD", ""),
            "HOST": env("DB_HOST", "127.0.0.1"),
            "PORT": env("DB_PORT", "3306"),
            "OPTIONS": {"charset": "utf8mb4"},
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "OPTIONS": {"timeout": 20},
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = False
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# ---------------------------------------------------------------------- DRF & JWT
_chat_rate = "10000/min" if TESTING else env("CHAT_RATE_LIMIT", "30/min")
_login_rate = "10000/min" if TESTING else env("LOGIN_RATE_LIMIT", "30/min")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "chat": _chat_rate,
        "login": _login_rate,
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": False,
    "BLACKLIST_AFTER_ROTATION": False,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# --------------------------------------------------------------------------- CORS
_cors_default = env("FRONTEND_ORIGIN", "http://localhost:5173") + ",http://127.0.0.1:5173"
CORS_ALLOWED_ORIGINS = list(
    dict.fromkeys(
        o.strip()
        for o in env("CORS_ALLOWED_ORIGINS", _cors_default).split(",")
        if o.strip()
    )
)

# ------------------------------------------------------------------ LLM & Agentic
# Supports: mock | openai (including OpenAI-compatible Groq/Ollama/etc.) | anthropic
OPENAI_API_KEY = env("OPENAI_API_KEY") or env("LLM_API_KEY")
OPENAI_BASE_URL = env("OPENAI_BASE_URL") or env("LLM_BASE_URL")
OPENAI_MODEL = env("OPENAI_MODEL") or env("LLM_MODEL") or "gpt-4o-mini"

ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = env("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")

_raw_provider = env("LLM_PROVIDER", "").strip().lower()
if _raw_provider:
    LLM_PROVIDER = _raw_provider
elif OPENAI_API_KEY:
    LLM_PROVIDER = "openai"
elif ANTHROPIC_API_KEY:
    LLM_PROVIDER = "anthropic"
else:
    LLM_PROVIDER = "mock"

AGENT_MAX_STEPS = env_int("AGENT_MAX_STEPS", 6)
AGENT_HISTORY_MESSAGES = env_int("AGENT_HISTORY_MESSAGES", 10)
CHAT_MESSAGE_MAX_CHARS = env_int("CHAT_MESSAGE_MAX_CHARS", 2000)

# ---------------------------------------------------------------------------- RAG
EMBEDDING_BACKEND = env("EMBEDDING_BACKEND", "hash").strip().lower()  # hash | openai
OPENAI_EMBEDDING_MODEL = env("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
POLICY_DIR = BASE_DIR / "knowledge" / "policies"
RAG_TOP_K = env_int("RAG_TOP_K", 4)
RAG_MIN_SCORE = env_float("RAG_MIN_SCORE", 0.10)

# ------------------------------------------------------------------------ Logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "loggers": {
        "agent": {"handlers": ["console"], "level": "WARNING" if TESTING else "INFO", "propagate": False},
        "support": {"handlers": ["console"], "level": "WARNING" if TESTING else "INFO", "propagate": False},
        "store": {"handlers": ["console"], "level": "WARNING" if TESTING else "INFO", "propagate": False},
    },
}
