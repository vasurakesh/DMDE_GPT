from functools import lru_cache

import redis
import redis.asyncio
from django.conf import settings


@lru_cache(maxsize=1)
def client() -> redis.Redis:
    """Shared synchronous client for request handlers and tasks."""
    return redis.Redis.from_url(settings.VALKEY_URL, decode_responses=True)


def async_client() -> redis.asyncio.Redis:
    """New asynchronous client. The caller owns it and must close it."""
    return redis.asyncio.Redis.from_url(settings.VALKEY_URL, decode_responses=True)
