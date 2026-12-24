from pathlib import Path

import structlog

from . import env

BASE_DIR = Path(__file__).resolve().parent.parent
VERSION = "0.5.0"

DEBUG = env.flag("DMDEGPT_DEBUG", False)
SECRET_KEY = env.text("DMDEGPT_SECRET_KEY")
ALLOWED_HOSTS = env.items("DMDEGPT_ALLOWED_HOSTS", "localhost")
CSRF_TRUSTED_ORIGINS = env.items("DMDEGPT_TRUSTED_ORIGINS", "https://localhost")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.postgres",
    "channels",
    "rest_framework",
    "drf_spectacular",
    "core",
    "audit",
    "access",
    "accounts",
    "models_registry",
    "projects",
    "knowledge",
    "chat",
    "memory",
    "artifacts",
    "learning",
    "skills",
    "agents",
]

MIDDLEWARE = [
    "core.middleware.RequestContextMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.SessionActivityMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "dmdegpt.urls"
ASGI_APPLICATION = "dmdegpt.asgi.application"
TEMPLATES = []
APPEND_SLASH = False

# The web and worker processes connect as a restricted role. Migrations run as the owner.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": env.text("DMDEGPT_DB_HOST", "localhost"),
        "PORT": env.text("DMDEGPT_DB_PORT", "5432"),
        "NAME": env.text("DMDEGPT_DB_NAME", "dmdegpt"),
        "USER": env.text("DMDEGPT_DB_USER", "dmdegpt_app"),
        "PASSWORD": env.text("DMDEGPT_DB_PASSWORD"),
        "OPTIONS": {
            "pool": {
                "min_size": 1,
                "max_size": env.number("DMDEGPT_DB_POOL_SIZE", 10),
                "timeout": 15,
            }
        },
    }
}
DATABASE_APP_ROLE = env.text("DMDEGPT_DB_APP_ROLE", "dmdegpt_app")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

VALKEY_URL = env.text("DMDEGPT_VALKEY_URL", "redis://localhost:6379/0")
if _valkey_password := env.text("DMDEGPT_VALKEY_PASSWORD", ""):
    VALKEY_URL = VALKEY_URL.replace("://", f"://:{_valkey_password}@", 1)
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": VALKEY_URL,
        "KEY_PREFIX": "cache",
    }
}

AUTH_USER_MODEL = "accounts.User"
# Usernames are unique without regard to case, through a database constraint.
SILENCED_SYSTEM_CHECKS = ["auth.W004"]
AUTHENTICATION_BACKENDS = ["accounts.backends.LocalBackend"]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": env.number("DMDEGPT_PASSWORD_MIN_LENGTH", 12)},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_MAX_FAILURES = env.number("DMDEGPT_LOGIN_MAX_FAILURES", 5)
LOGIN_LOCK_MINUTES = env.number("DMDEGPT_LOGIN_LOCK_MINUTES", 15)

SECURE_COOKIES = env.flag("DMDEGPT_SECURE_COOKIES", True)
SESSION_COOKIE_AGE = env.number("DMDEGPT_SESSION_IDLE_MINUTES", 480) * 60
SESSION_SAVE_EVERY_REQUEST = False  # SessionActivityMiddleware extends the session.
SESSION_COOKIE_SECURE = SECURE_COOKIES
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SAMESITE = "Strict"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
X_FRAME_OPTIONS = "DENY"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["core.auth.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["access.permissions.HasRequiredPermissions"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.PagePagination",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "core.exceptions.handler",
    "DEFAULT_THROTTLE_RATES": {
        "login": env.text("DMDEGPT_RATE_LOGIN", "20/min"),
        "generate": env.text("DMDEGPT_RATE_GENERATE", "30/min"),
        "upload": env.text("DMDEGPT_RATE_UPLOAD", "120/min"),
        "search": env.text("DMDEGPT_RATE_SEARCH", "30/min"),
    },
    "NUM_PROXIES": 1,
}
SPECTACULAR_SETTINGS = {
    "TITLE": "DMDEGPT API",
    "VERSION": VERSION,
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "MessageStatusEnum": "chat.models.Message.Status",
        "ReasoningLevelEnum": "models_registry.models.ReasoningLevel",
        "ReasoningChoiceEnum": "accounts.serializers.REASONING_CHOICES",
        "ProviderKindEnum": "models_registry.models.ModelProvider.Kind",
        "ModelRoleEnum": "models_registry.models.RegisteredModel.Role",
        "AccessLevelEnum": "access.models.AccessGrant.Level",
        "PrincipalEnum": "access.models.AccessGrant.Principal",
        "VersionStatusEnum": "knowledge.models.DocumentVersion.Status",
        "JobStatusEnum": "knowledge.models.IngestionJob.Status",
        "ChangeKindEnum": "knowledge.serializers.CHANGE_KINDS",
        "GroundingEnum": "chat.models.Message.Grounding",
        "ArtifactKindEnum": "artifacts.models.Artifact.Kind",
        "StudioTaskEnum": "artifacts.models.StudioJob.Task",
        "StudioStatusEnum": "artifacts.models.StudioJob.Status",
        "VersionReasonEnum": "artifacts.models.ArtifactVersion.Reason",
        "AnswerModeEnum": "chat.models.Message.Mode",
        "RunKindEnum": "agents.models.Run.Kind",
        "RunStatusEnum": "agents.models.Run.Status",
        "WaitingForEnum": "agents.models.Run.WaitingFor",
        "StepStatusEnum": "agents.models.Step.Status",
        "DecisionEnum": "agents.models.Approval.Decision",
        "SkillCategoryEnum": "skills.models.Skill.Category",
        "SkillStatusEnum": "skills.models.SkillVersion.Status",
        "SkillOriginEnum": "skills.models.SkillVersion.Origin",
        "SkillOutcomeEnum": "skills.models.SkillExecution.Outcome",
    },
}

GATEWAY_URL = env.text("DMDEGPT_GATEWAY_URL", "http://localhost:8100")
GATEWAY_TOKEN = env.text("DMDEGPT_GATEWAY_TOKEN")
CHAT_WORKER_CONCURRENCY = env.number("DMDEGPT_CHAT_CONCURRENCY", 64)
# The most text from documents that goes to a model with one question.
SOURCE_TOKENS = env.number("DMDEGPT_SOURCE_TOKENS", 24_000)
SEARCH_CONCURRENCY = env.number("DMDEGPT_SEARCH_CONCURRENCY", 8)
CHAT_MAX_INPUT_CHARS = env.number("DMDEGPT_CHAT_MAX_INPUT_CHARS", 100_000)
TEMPORARY_CHAT_HOURS = env.number("DMDEGPT_TEMPORARY_CHAT_HOURS", 24)
DELETED_CHAT_DAYS = env.number("DMDEGPT_DELETED_CHAT_DAYS", 30)

# Uploads and what is made from them. Only paths and text go into the database.
FILES_DIR = env.text("DMDEGPT_FILES_DIR", "/data/files")
FILE_UPLOAD_HANDLERS = ["django.core.files.uploadhandler.TemporaryFileUploadHandler"]
MAX_UPLOAD_MB = env.number("DMDEGPT_MAX_UPLOAD_MB", 200)
MAX_PAGES = env.number("DMDEGPT_MAX_PAGES", 2000)
DELETED_DOCUMENT_DAYS = env.number("DMDEGPT_DELETED_DOCUMENT_DAYS", 30)
PARSER_JOBS_DIR = env.text("DMDEGPT_PARSER_JOBS_DIR", "/data/jobs")
# The converter does the same for the files of the studio, so that they never wait behind a scan.
CONVERTER_JOBS_DIR = env.text("DMDEGPT_CONVERTER_JOBS_DIR", "/data/studio-jobs")
CONVERTER_TIMEOUT_MINUTES = env.number("DMDEGPT_CONVERTER_TIMEOUT_MINUTES", 10)
MAX_ARTIFACT_MB = env.number("DMDEGPT_MAX_ARTIFACT_MB", 20)
MAX_IMAGE_MB = env.number("DMDEGPT_MAX_IMAGE_MB", 20)
MAX_IMPORT_MB = env.number("DMDEGPT_MAX_IMPORT_MB", 50)
DELETED_ARTIFACT_DAYS = env.number("DMDEGPT_DELETED_ARTIFACT_DAYS", 30)
PARSER_TIMEOUT_MINUTES = env.number("DMDEGPT_PARSER_TIMEOUT_MINUTES", 60)
OCR_LANGUAGES = env.items("DMDEGPT_OCR_LANGUAGES", "eng")
QDRANT_URL = env.text("DMDEGPT_QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = env.text("DMDEGPT_QDRANT_API_KEY", "")
CLAMAV_HOST = env.text("DMDEGPT_CLAMAV_HOST", "")
CLAMAV_PORT = env.number("DMDEGPT_CLAMAV_PORT", 3310)

# Scripts of skills run on another machine. Without one they are refused.
SANDBOX_URL = env.text("DMDEGPT_SANDBOX_URL", "")
SANDBOX_CERTIFICATE = env.text("DMDEGPT_SANDBOX_CERTIFICATE", "")
SANDBOX_TOKEN = env.text("DMDEGPT_SANDBOX_TOKEN", "")
SANDBOX_TIMEOUT_SECONDS = env.number("DMDEGPT_SANDBOX_TIMEOUT_SECONDS", 60)
APPROVAL_DAYS = env.number("DMDEGPT_APPROVAL_DAYS", 7)
FINISHED_RUN_DAYS = env.number("DMDEGPT_FINISHED_RUN_DAYS", 180)

CELERY_BROKER_URL = VALKEY_URL
CELERY_TASK_IGNORE_RESULT = True
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_ACKS_LATE = True
# These need the models or take long. A worker of their own keeps them from delaying the rest.
CELERY_TASK_ROUTES = {
    "knowledge.tasks.process": {"queue": "ingest"},
    "knowledge.tasks.reindex": {"queue": "ingest"},
    "artifacts.tasks.run": {"queue": "studio"},
    "agents.tasks.work": {"queue": "agent"},
}
# One long document must not hold up others that already wait behind it.
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
# A task that is still running after this long is given to a second worker, which finds the job
# taken and does nothing.
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 6 * 3600}
CELERY_BEAT_SCHEDULE = {
    "requeue-ingestion": {"task": "knowledge.tasks.requeue_lost", "schedule": 60},
    "reindex": {"task": "knowledge.tasks.reindex", "schedule": 60},
    "purge-documents": {"task": "knowledge.tasks.purge_deleted", "schedule": 3600},
    "fail-lost-studio-jobs": {"task": "artifacts.tasks.fail_lost", "schedule": 60},
    "purge-artifacts": {"task": "artifacts.tasks.purge", "schedule": 3600},
    "recover-runs": {"task": "agents.tasks.recover", "schedule": 60},
    "purge-runs": {"task": "agents.tasks.purge", "schedule": 3600},
    "purge-skills": {"task": "skills.tasks.purge_deleted", "schedule": 3600},
    "purge-chats": {"task": "chat.tasks.purge_expired_conversations", "schedule": 3600},
    "purge-notes": {"task": "memory.tasks.purge_deleted_notes", "schedule": 3600},
    "purge-sessions": {"task": "accounts.tasks.purge_expired_sessions", "schedule": 3600},
    "verify-audit": {"task": "audit.tasks.verify_chain", "schedule": 86400},
}

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

LOG_LEVEL = env.text("DMDEGPT_LOG_LEVEL", "INFO")
_shared_processors = [
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.add_log_level,
    structlog.stdlib.add_logger_name,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
]
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        *_shared_processors,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": structlog.stdlib.ProcessorFormatter,
            "foreign_pre_chain": _shared_processors,
            "processors": [
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.format_exc_info,
                structlog.processors.JSONRenderer(),
            ],
        }
    },
    "handlers": {"stdout": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["stdout"], "level": LOG_LEVEL},
    "loggers": {
        "django": {"level": "INFO"},
        "httpx": {"level": "WARNING"},
        "uvicorn.access": {"level": "WARNING"},
    },
}
