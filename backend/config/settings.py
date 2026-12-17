import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY (see backend/.env.example).")
# Safe by default: debug must be switched on explicitly (scripts/init_env.py does this for local dev).
DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,backend,testserver").split(",")
INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    "channels",
    "tracking",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
ASGI_APPLICATION = "config.asgi.application"
if os.getenv("DB_ENGINE") == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB", "trackpoint"),
            "USER": os.getenv("POSTGRES_USER", "trackpoint"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": os.getenv("POSTGRES_HOST", "localhost"),
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
        }
    }
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CHANNEL_LAYERS = (
    {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
    if os.getenv("IN_MEMORY_CHANNELS") == "true"
    else {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [REDIS_URL]},
        }
    }
)
TESTING = "test" in sys.argv
# Number of reverse proxies in front of Daphne (Nginx = 1). 0 means trust only the socket address.
# Used for the client IP in the audit log and in API throttling; never trust X-Forwarded-For blindly.
TRUSTED_PROXIES = int(os.getenv("TRUSTED_PROXIES", "0"))
TOKEN_TTL_HOURS = float(os.getenv("TOKEN_TTL_HOURS", "12"))
LOCKOUT_SECONDS = int(os.getenv("LOCKOUT_SECONDS", "900"))
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["tracking.api.authentication.ExpiringTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["tracking.api.permissions.ActionPermission"],
    "DEFAULT_PAGINATION_CLASS": "tracking.api.pagination.FlexPagination",
    "PAGE_SIZE": 10,
    "EXCEPTION_HANDLER": "tracking.api.permissions.exception_handler",
    "NUM_PROXIES": TRUSTED_PROXIES,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100000/min" if TESTING else os.getenv("THROTTLE_ANON", "60/min"),
        "user": "100000/min" if TESTING else os.getenv("THROTTLE_USER", "600/min"),
        "login": "100000/min" if TESTING else os.getenv("THROTTLE_LOGIN", "10/min"),
    },
}
# The JSON API only: the HTML browsable API is a development aid.
if DEBUG:
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ]
else:
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = ["rest_framework.renderers.JSONRenderer"]
# Throttle counters live in process memory (one Daphne process). Use a shared cache to scale out.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
# Behind Nginx/a platform proxy that terminates HTTPS.
CSRF_TRUSTED_ORIGINS = [o for o in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if o]
# Render exposes the public hostname automatically.
_render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if _render_host:
    ALLOWED_HOSTS.append(_render_host)
    CSRF_TRUSTED_ORIGINS.append(f"https://{_render_host}")
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
CORS_ALLOWED_ORIGINS = os.getenv(
    "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",")
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
UNSEEN_SECONDS = int(os.getenv("UNSEEN_SECONDS", "600"))
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
# Optional broker credentials. Required by the production broker (compose.prod.yaml); dev is anonymous.
MQTT_USERNAME = os.getenv("MQTT_USERNAME", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")
# Lets admins inject test scans from the dashboard. Off unless explicitly enabled (demo/dev only).
SIMULATOR_CONTROLS = os.getenv("SIMULATOR_CONTROLS", "false").lower() == "true"
REPORT_ROOT = BASE_DIR / "reports"
CELERY_BROKER_URL = REDIS_URL
# Daily report time (UTC). Defaults to 00:05; override with REPORT_HOUR / REPORT_MINUTE.
CELERY_BEAT_SCHEDULE = {
    "daily-movement-report": {
        "task": "tracking.tasks.daily_report",
        "schedule": __import__("celery.schedules", fromlist=["crontab"]).crontab(
            hour=int(os.getenv("REPORT_HOUR", "0")), minute=int(os.getenv("REPORT_MINUTE", "5"))
        ),
    }
}
