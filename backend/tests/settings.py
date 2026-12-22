"""Settings for tests. They need a real PostgreSQL and a real Valkey."""

import os

os.environ.setdefault("DMDEGPT_SECRET_KEY", "only-for-tests-0123456789012345678901234567890123")
os.environ.setdefault("DMDEGPT_DB_USER", "postgres")
os.environ.setdefault("DMDEGPT_DB_PASSWORD", "dev")
os.environ.setdefault("DMDEGPT_GATEWAY_TOKEN", "only-for-tests")

from dmdegpt.settings import *  # noqa: F403
from dmdegpt.settings import CACHES, DATABASES, REST_FRAMEWORK, env

ALLOWED_HOSTS = ["testserver", "localhost"]
SECURE_COOKIES = SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
REST_FRAMEWORK["TEST_REQUEST_DEFAULT_FORMAT"] = "json"
CELERY_BROKER_URL = "memory://"
DATABASES["default"]["OPTIONS"] = {}  # A pool would keep the test database from being dropped.
# Each parallel test process empties its own database.
_worker = int(os.environ.get("PYTEST_XDIST_WORKER", "gw0").removeprefix("gw"))
VALKEY_URL = env.text("DMDEGPT_TEST_VALKEY_URL", "redis://localhost:6379") + f"/{15 - _worker}"
CACHES["default"]["LOCATION"] = VALKEY_URL
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {"login": "20/min", "generate": "1000/min"}
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] |= {"upload": "1000/min", "search": "1000/min"}
