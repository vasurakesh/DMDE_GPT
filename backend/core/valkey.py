from functools import lru_cache

import redis
import redis.asyncio
from django.conf import settings


@lru_cache(maxsize=1)
def client() -> redis.Redis:
    """Shared synchronous client for request handlers and tasks."""
    return redis.Redis.from_url(settings.VALKEY_URL, decode_responses=True)


def wait_for(key: str, seconds: int) -> str | None:
    """The first value of a list, as soon as there is one. The client above gives up after 5 s."""
    with redis.Redis.from_url(
        settings.VALKEY_URL, decode_responses=True, socket_timeout=seconds + 5
    ) as waiting:
        answer = waiting.blpop([key], timeout=seconds)
    return answer and answer[1]


def async_client() -> redis.asyncio.Redis:
    """New asynchronous client. The caller owns it and must close it.

    It allows for commands that wait up to 20 seconds for something to arrive.
    """
    return redis.asyncio.Redis.from_url(
        settings.VALKEY_URL, decode_responses=True, socket_timeout=25
    )
