"""Settings shared by every environment. Secrets and per-machine values come from the environment (.env)."""

from datetime import date, timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "axes",
    # Project apps
    "apps.accounts",
    "apps.audit",
    "apps.core",
    "apps.people",
    "apps.catalogue",
    "apps.quotations",
    "apps.visits",
    "apps.clinic",
    "apps.finance",
    "apps.documents",
    "apps.marketing",
    "apps.gcal",
    "apps.backups",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Every page needs a login unless its view is explicitly marked @login_not_required.
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "apps.audit.middleware.CurrentUserMiddleware",
    "apps.core.support.SupportMiddleware",  # A1: Kartela support only inside its open visit, an hour at most
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "apps.core.control.PlatformBoundary",
    "apps.core.subscription.PausedMiddleware",
    # P2c: pages of a module that is off in this clinic's plan answer "not in this clinic's plan" (apps/core/modules.py)
    "apps.core.modules.ModuleMiddleware",
]

# 3.6 Billing: the date this clinic's copy is paid until (empty = never paused), then a grace period.
PAID_UNTIL = date.fromisoformat(env("PAID_UNTIL")) if env("PAID_UNTIL", default="") else None  # YYYY-MM-DD
PAID_GRACE_DAYS = env.int("PAID_GRACE_DAYS", default=14)
# 5.2/5.3: Kartela's control page reads this copy's status and sets its paid-until date with this key (no Redeploy).
# Set the account ID only on a separate installation with its own empty database.
KARTELA_OPERATOR_ID = env.int("KARTELA_OPERATOR_ID", default=0)
KARTELA_PLAN = env("KARTELA_PLAN", default="")
KARTELA_CONFIG_VERSION = env.int("KARTELA_CONFIG_VERSION", default=0)
KARTELA_CONTROL_KEY = env("KARTELA_CONTROL_KEY", default="")
KARTELA_OPERATOR = env.bool("KARTELA_OPERATOR", default=False)
# Every clinic at <name>.<KARTELA_DOMAIN> (owner, 2026-12-17: one place to change it when the domain changes).
KARTELA_DOMAIN = env("KARTELA_DOMAIN", default="kartela.al")

# The admin lives at a non-obvious address set per server (spec §21); "admin/" only on this PC.
ADMIN_URL = env("DJANGO_ADMIN_URL", default="admin/")

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.i18n",
                "apps.core.context_processors.navigation",
                "apps.core.context_processors.clinic",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["ATOMIC_REQUESTS"] = False
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DATABASE_CONN_MAX_AGE", default=60)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Custom user model from day one, so individual staff accounts and roles can be added later (spec §3).
AUTH_USER_MODEL = "accounts.User"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:home"
CSRF_FAILURE_VIEW = "apps.core.views.csrf_failure"  # an expired form never shows Django's technical page
LOGOUT_REDIRECT_URL = "accounts:login"

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",  # must be first: blocks locked-out logins
    "django.contrib.auth.backends.ModelBackend",
]

# Login rate limiting (spec §3, §21). The lock applies to the username *from one IP address*, so someone
# guessing passwords from elsewhere cannot lock the whole clinic out of the shared account.
AXES_FAILURE_LIMIT = env.int("LOGIN_FAILURE_LIMIT", default=5)
AXES_COOLOFF_TIME = timedelta(minutes=env.int("LOGIN_LOCKOUT_MINUTES", default=30))
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "accounts/locked_out.html"
AXES_VERBOSE = False
AXES_CLIENT_IP_CALLABLE = "apps.core.middleware.client_ip"  # each device apart behind the proxy (2026-12-19)
PASSWORD_RESET_TIMEOUT = 60 * 60  # a "Forgot password?" link works for 1 hour, once (owner, 2026-12-17)

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Languages (spec §4). The clinic works in Europe/Tirane time.
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("it", "Italiano"), ("sq", "Shqip")]  # Shqip: Klinika and its receipts first (2026-12-09)
LANGUAGE_COOKIE_AGE = 365 * 24 * 3600  # each computer and phone remembers its language
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = env("TIME_ZONE", default="Europe/Tirane")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

# Private uploads (patient files, logo). Never served from a public URL; access goes through checked views.
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", default=str(BASE_DIR / "private_media")))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    "private": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": PRIVATE_MEDIA_ROOT, "base_url": None},
    },
    # Where encrypted backups are kept. Live: a separate bucket at a different provider (config/settings/prod.py).
    "backups": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        # Overwriting is safe (a stored copy is named by its own content) and saves a "does it exist?" check per file.
        "OPTIONS": {"location": Path(env("BACKUP_ROOT", default=str(BASE_DIR / "backups"))), "base_url": None,
                    "allow_overwrite": True},
    },
}
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
# Background jobs
CELERY_BROKER_URL = env("REDIS_URL")
CELERY_RESULT_BACKEND = env("REDIS_URL")
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BEAT_SCHEDULE = {
    "worker-heartbeat": {"task": "core.worker_heartbeat", "schedule": 120, "options": {"expires": 90}},
    # Automatic jobs (spec: everything automated). Each one is safe to run twice.
    "expire-preventivs": {"task": "quotations.expire", "schedule": 60 * 60},  # hourly; cheap and idempotent
    "purge-deleted-preventivs": {"task": "quotations.purge_deleted", "schedule": 15 * 60},  # deleted ones kept 6 hours
    "backup-daily": {"task": "backups.daily", "schedule": crontab(hour=2, minute=30)},
    "backup-monthly": {"task": "backups.monthly", "schedule": crontab(day_of_month=1, hour=3, minute=30)},
    "restore-test-weekly": {"task": "backups.restore_test", "schedule": crontab(day_of_week="sunday", hour=4, minute=30)},
    "journeys": {"task": "people.refresh_journeys", "schedule": crontab(hour=0, minute=20)},
    "auto-tags": {"task": "people.refresh_auto_tags", "schedule": crontab(minute=5)},  # hourly
    "meta-leads": {"task": "marketing.sync_leads", "schedule": 2 * 60},  # read-only checks, about 6 requests a minute
    "google-calendar": {"task": "gcal.sync", "schedule": 5 * 60},  # does nothing until Google is connected
    "exchange-rate": {"task": "core.exchange_rate", "schedule": crontab(hour="13,18", minute=10, day_of_week="mon-fri")},
    "meta-spend": {"task": "marketing.sync_spend", "schedule": crontab(hour=5, minute=15)},
    "messages": {"task": "clinic.messages", "schedule": 5 * 60},  # N1: off until Settings → Messages is switched on
    "lab-mailbox": {"task": "clinic.lab_mailbox", "schedule": crontab(minute="*/5")},  # off until set up
    "health-alert": {"task": "core.health_alert", "schedule": crontab(hour=8, minute=0)},
    "package-retry": {"task": "core.package_retry", "schedule": 5 * 60},  # P2f: platform only, no-op on a clinic
}

# 3.4 Demo site: only the demo copy sets DEMO_SITE=true; its made-up clinic is rebuilt every night at 03:00.
DEMO_SITE = env.bool("DEMO_SITE", default=False)
DEMO_PASSWORD = env("DEMO_PASSWORD", default="")
if DEMO_SITE:
    CELERY_BEAT_SCHEDULE["demo-reset"] = {"task": "core.demo_reset", "schedule": crontab(hour=3, minute=0)}
    LANGUAGE_CODE = "sq"  # prospects are Albanian clinics: Albanian first, the switch still offers the others
    MIDDLEWARE.insert(MIDDLEWARE.index("django.middleware.locale.LocaleMiddleware"), "apps.core.middleware.demo_language")

# N1: automatic messages to patients really leave the CRM only with MESSAGES_LIVE=true; otherwise (test copies,
# development, tests) every channel is the test provider and nothing is sent anywhere.
MESSAGES_LIVE = env.bool("MESSAGES_LIVE", default=False)
WAITLIST_LIVE = env.bool("WAITLIST_LIVE", default=False)

# E-mail out (health alerts to the Owner, 2.2). EMAIL_URL e.g. smtp+tls://user:app-password@smtp.gmail.com:587;
# without it e-mails only go to the log.
vars().update(env.email_url("EMAIL_URL", default="consolemail://"))
EMAIL_TIMEOUT = 30  # seconds: without it a mail server that stops answering holds the worker for good
# The sender: the mail account itself (Gmail refuses or rewrites any other address; "crm@localhost" lands in spam).
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default=f"Kartela <{vars().get('EMAIL_HOST_USER')}>"
                         if vars().get("EMAIL_HOST_USER") else "crm@localhost")

# Who built and supports this CRM: shown at the bottom of every page (and reused when installing it for another clinic).
DEVELOPER = {
    "name": env("DEVELOPER_NAME", default="Bergi Shkembi"),
    "phone": env("DEVELOPER_PHONE", default="+355683033333"),
    "phone_display": env("DEVELOPER_PHONE_DISPLAY", default="+355 68 303 3333"),
    "email": env("DEVELOPER_EMAIL", default="bergishkembi7@gmail.com"),
}
DEVELOPER["initials"] = "".join(word[0] for word in DEVELOPER["name"].split()[:2]).upper()

# Where a clinic pays Kartela by bank transfer (owner, 2026-12-18): the window on a paused copy. Kartela's own account,
# the same for every clinic. No IBAN yet = the window asks for the bank details on WhatsApp.
KARTELA_BANK = {
    "payee": env("KARTELA_PAYEE", default="Denilda Turhani"),
    "iban": env("KARTELA_IBAN", default=""),
    "bank": env("KARTELA_BANK", default=""),
    "paypal": env("KARTELA_PAYPAL", default=""),  # PayPal payment links "39=<link> 79=<link>" (2026-12-19); empty = none
}

# Meta (docs/META.md). The Graph API version is updated here when Meta retires it (about every two years).
META_GRAPH_VERSION = env("META_GRAPH_VERSION", default="v24.0")

# Backups (spec §22, docs/BACKUPS.md). The key encrypts every backup: keep a copy somewhere safe, away from this server.
BACKUP_ROOT = Path(env("BACKUP_ROOT", default=str(BASE_DIR / "backups")))
BACKUP_ENCRYPTION_KEY = env("BACKUP_ENCRYPTION_KEY", default="")
RESTORE_TEST_DATABASE_NAME = env("RESTORE_TEST_DATABASE_NAME", default="dentalcrm_restore_test")
# Database used to create/drop the throw-away restore-test database (some hosts name it differently).
RESTORE_TEST_ADMIN_DATABASE = env("RESTORE_TEST_ADMIN_DATABASE", default="postgres")

# Sessions: logged out after 30 minutes without use (the clinic's choice, 2026-10-26), or when the browser closes.
# A page that is open and being used keeps the session alive (static/js/app.js pings core:alive).
SESSION_COOKIE_AGE = env.int("SESSION_IDLE_SECONDS", default=30 * 60)

# Shared by every server process (who is on which page: apps/core/live.py). Same Redis as the background jobs.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": env("REDIS_URL"),
                      "KEY_PREFIX": "ddc"}}
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"

# Optional error monitoring. Patient data is never sent: no request bodies, cookies, users or local variables.
SENTRY_DSN = env("SENTRY_DSN", default="")
if SENTRY_DSN:
    import sentry_sdk

    def _scrub(event, hint):
        event.pop("user", None)
        request = event.get("request") or {}
        for key in ("data", "cookies", "headers", "query_string"):
            request.pop(key, None)
        for exc in (event.get("exception") or {}).get("values", []):
            for frame in (exc.get("stacktrace") or {}).get("frames", []):
                frame.pop("vars", None)
        return event

    sentry_sdk.init(dsn=SENTRY_DSN, send_default_pii=False, include_local_variables=False, before_send=_scrub,
                    traces_sample_rate=0.0, environment=env("SENTRY_ENVIRONMENT", default="production"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {  # the PDF engine and font tools are very chatty at INFO level
        "weasyprint": {"level": "WARNING"}, "fontTools": {"level": "WARNING"},
    },
}

# Inbound callbacks are disabled until both dedicated secrets are configured.
DREAM_HOST = "dentalcrm.2.28.204.105.sslip.io"
# Owner, 2026-12-15: the patient QR is on faturas; on preventivi only when QUOTE_QR=true, never on visit PDFs.
QUOTE_QR = env.bool("QUOTE_QR", default=False)
# Coolify passes a variable that is not filled in as empty text: empty means the default, not "off"
DREAM_PREVENTIV = env.bool("DREAM_PREVENTIV") if env("DREAM_PREVENTIV", default="") else DREAM_HOST in ALLOWED_HOSTS
KARTELA_PUBLIC_ORIGIN = (env("KARTELA_PUBLIC_ORIGIN", default="") or (
    "https://" + DREAM_HOST if DREAM_PREVENTIV and DREAM_HOST in ALLOWED_HOSTS else ""
)).strip().rstrip("/")
# A copy made for another clinic (new_clinic gives it the panel's key), or the panel itself: never starts with DREAM's data
OTHER_CLINIC = bool(KARTELA_CONTROL_KEY or KARTELA_OPERATOR_ID) and not DREAM_PREVENTIV
WHATSAPP_APP_SECRET = env("WHATSAPP_APP_SECRET", default="")
WHATSAPP_VERIFY_TOKEN = env("WHATSAPP_VERIFY_TOKEN", default="")
