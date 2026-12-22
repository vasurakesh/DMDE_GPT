import asyncio

import pytest

from dmdegateway.queue import ModelQueue, QueueFull


async def _run(queue, order, name, user="u", priority="interactive"):
    async with queue.slot(user, priority):
        order.append(name)
        await asyncio.sleep(0)


async def _start(queue, *jobs):
    """Hold the queue, line the jobs up behind it, then let them run."""
    order, tasks = [], []
    async with queue.slot("holder", "interactive"):
        for job in jobs:
            tasks.append(asyncio.create_task(_run(queue, order, *job)))
            await asyncio.sleep(0)
    await asyncio.gather(*tasks)
    assert (queue.running, queue.waiting) == (0, 0)
    return order


async def test_priority_then_arrival():
    order = await _start(
        ModelQueue(1, 10),
        ("batch", "a", "batch"),
        ("agent", "b", "agent"),
        ("first", "c"),
        ("second", "d"),
    )
    assert order == ["first", "second", "agent", "batch"]


async def test_a_busy_user_does_not_hold_up_others():
    queue, order = ModelQueue(2, 10), []
    async with queue.slot("busy", "interactive"):
        async with queue.slot("other", "interactive"):
            tasks = []
            for name, user in [("busy-2", "busy"), ("new", "new")]:
                tasks.append(asyncio.create_task(_run(queue, order, name, user)))
                await asyncio.sleep(0)
        await asyncio.gather(*tasks)
    assert order == ["new", "busy-2"]


async def test_full_queue_and_cancelled_waiters():
    queue = ModelQueue(1, 1)
    async with queue.slot("a", "interactive"):
        waiting = asyncio.create_task(_run(queue, [], "x"))
        await asyncio.sleep(0)
        with pytest.raises(QueueFull):
            async with queue.slot("b", "interactive"):
                pass
        waiting.cancel()
        await asyncio.gather(waiting, return_exceptions=True)
        assert queue.waiting == 0
    assert queue.running == 0


async def test_cancelled_at_the_moment_of_admission():
    queue = ModelQueue(1, 5)
    async with queue.slot("a", "interactive"):
        waiting = asyncio.create_task(_run(queue, [], "x"))
        await asyncio.sleep(0)
    waiting.cancel()  # Already admitted, but not running yet.
    await asyncio.gather(waiting, return_exceptions=True)
    assert queue.running == 0


async def test_raising_the_limit_lets_waiters_in():
    queue, order = ModelQueue(1, 5), []
    async with queue.slot("a", "interactive"):
        task = asyncio.create_task(_run(queue, order, "x"))
        await asyncio.sleep(0)
        queue.set_limit(2)
        await task
    assert order == ["x"]
