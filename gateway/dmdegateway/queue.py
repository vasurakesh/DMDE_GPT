"""Decide which waiting request a model serves next."""

import asyncio
import itertools
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

PRIORITY = {"interactive": 0, "agent": 1, "batch": 2}


class QueueFull(Exception):
    pass


class ModelQueue:
    """Runs up to `limit` requests at once, highest priority first.

    Within a priority, a user with fewer requests in progress goes first, so that one person
    with many open questions cannot hold up everyone else.
    """

    def __init__(self, limit: int, max_waiting: int):
        self.limit = limit
        self.max_waiting = max_waiting
        self.running = 0
        self._running_by_user: Counter[str] = Counter()
        self._waiting: list[tuple[int, int, str, asyncio.Future]] = []
        self._order = itertools.count()

    @property
    def waiting(self) -> int:
        return len(self._waiting)

    def set_limit(self, limit: int):
        self.limit = limit
        self._admit()

    @asynccontextmanager
    async def slot(self, user: str, priority: str) -> AsyncIterator[None]:
        if self.running >= self.limit or self._waiting:
            await self._wait(user, priority)
        else:
            self._take(user)
        try:
            yield
        finally:
            self.running -= 1
            self._running_by_user[user] -= 1
            if not self._running_by_user[user]:
                del self._running_by_user[user]
            self._admit()

    async def _wait(self, user, priority):
        if len(self._waiting) >= self.max_waiting:
            raise QueueFull
        future = asyncio.get_running_loop().create_future()
        entry = (PRIORITY[priority], next(self._order), user, future)
        self._waiting.append(entry)
        self._admit()
        try:
            await future
        except asyncio.CancelledError:
            if future.done() and not future.cancelled():
                # Admitted at the same moment as it was cancelled: hand the slot on.
                self.running -= 1
                self._running_by_user[user] -= 1
                self._admit()
            else:
                self._waiting.remove(entry)
            raise

    def _take(self, user):
        self.running += 1
        self._running_by_user[user] += 1

    def _admit(self):
        while self.running < self.limit and self._waiting:
            entry = min(self._waiting, key=lambda e: (e[0], self._running_by_user[e[2]], e[1]))
            self._waiting.remove(entry)
            _, _, user, future = entry
            self._take(user)
            future.set_result(None)
