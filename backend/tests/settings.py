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
DATABASES["default"]["OPTIONS"] = {}  # A pool would keep the test database from being dropped.
VALKEY_URL = env.text("DMDEGPT_TEST_VALKEY_URL", "redis://localhost:6379/15")
CACHES["default"]["LOCATION"] = VALKEY_URL
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {"login": "20/min", "generate": "1000/min"}
