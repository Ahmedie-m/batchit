"""Tests for batchit.async_batcher (asynchronous)."""

import asyncio
import math
from enum import IntEnum

import pytest

from batchit import async_batcher, async_batcher_with_meta


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

async def agen(items):
    """Simple async generator from a list."""
    for item in items:
        yield item


async def slow_agen(items, delay):
    """Async generator with a sleep between items."""
    for item in items:
        await asyncio.sleep(delay)
        yield item


async def collect(aiterable):
    return [batch async for batch in aiterable]


# ---------------------------------------------------------------------------
# size only
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_size_exact_multiple():
    result = await collect(async_batcher(agen(range(6)), size=2))
    assert result == [[0, 1], [2, 3], [4, 5]]


@pytest.mark.asyncio
async def test_size_with_remainder():
    result = await collect(async_batcher(agen(range(7)), size=3))
    assert result == [[0, 1, 2], [3, 4, 5], [6]]


@pytest.mark.asyncio
async def test_size_empty_iterable():
    result = await collect(async_batcher(agen([]), size=5))
    assert result == []


@pytest.mark.asyncio
async def test_size_larger_than_input():
    result = await collect(async_batcher(agen(range(3)), size=100))
    assert result == [[0, 1, 2]]


# ---------------------------------------------------------------------------
# timeout only
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_timeout_flushes_mid_stream():
    # Items arrive every 0.06 s; timeout = 0.1 s → multiple flushes
    result = await collect(async_batcher(slow_agen(range(4), 0.06), timeout=0.1))
    assert sum(len(b) for b in result) == 4
    assert len(result) >= 2


@pytest.mark.asyncio
async def test_timeout_real_flush_no_items():
    """Timeout fires even when source pauses — key async advantage."""
    async def pausing_gen():
        yield 1
        await asyncio.sleep(0.2)   # pause longer than timeout
        yield 2

    result = await collect(async_batcher(pausing_gen(), timeout=0.05))
    # First item flushed by timeout; second item as remainder
    assert result == [[1], [2]]


@pytest.mark.asyncio
async def test_timeout_no_flush_needed():
    result = await collect(async_batcher(agen(range(5)), timeout=5.0))
    assert result == [[0, 1, 2, 3, 4]]


# ---------------------------------------------------------------------------
# size + timeout together
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_size_fires_before_timeout():
    result = await collect(async_batcher(agen(range(6)), size=2, timeout=10.0))
    assert result == [[0, 1], [2, 3], [4, 5]]


@pytest.mark.asyncio
async def test_timeout_fires_before_size():
    result = await collect(async_batcher(slow_agen(range(4), 0.06), size=100, timeout=0.1))
    assert sum(len(b) for b in result) == 4
    assert len(result) >= 2


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_raises_if_no_args():
    with pytest.raises(ValueError, match="At least one"):
        async for _ in async_batcher(agen(range(5))):
            pass


@pytest.mark.asyncio
async def test_raises_if_size_zero():
    with pytest.raises(ValueError):
        async for _ in async_batcher(agen(range(5)), size=0):
            pass


@pytest.mark.asyncio
async def test_raises_if_timeout_zero():
    with pytest.raises(ValueError):
        async for _ in async_batcher(agen(range(5)), timeout=0):
            pass


@pytest.mark.asyncio
async def test_raises_if_maxsize_negative():
    with pytest.raises(ValueError, match="maxsize"):
        async for _ in async_batcher(agen(range(5)), size=2, maxsize=-1):
            pass


@pytest.mark.asyncio
async def test_items_not_dropped():
    source = list(range(17))
    batches = await collect(async_batcher(agen(source), size=5))
    assert [item for batch in batches for item in batch] == source


# ---------------------------------------------------------------------------
# robustness
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_multiple_consecutive_timeout_flushes():
    """Each slow item becomes its own batch — verifies per-flush state reset."""
    result = await collect(async_batcher(slow_agen(range(5), 0.1), timeout=0.05))
    assert sum(len(b) for b in result) == 5
    assert len(result) >= 3


@pytest.mark.asyncio
async def test_source_exception_flushes_buffer_before_propagating():
    """Buffered items are delivered before the source exception is re-raised."""
    async def broken_gen():
        yield 1
        yield 2
        raise RuntimeError("async source failed")

    batches = async_batcher(broken_gen(), size=10)
    assert await anext(batches) == [1, 2]
    with pytest.raises(RuntimeError, match="async source failed"):
        await anext(batches)


@pytest.mark.asyncio
async def test_min_size_flushes_after_timeout_deadline():
    """An expired timeout flushes as soon as min_size is subsequently reached."""
    async def source():
        yield 1
        await asyncio.sleep(0.08)
        yield 2
        yield 3

    result = await collect(
        async_batcher(source(), size=10, timeout=0.02, min_size=2)
    )
    assert result == [[1, 2], [3]]


@pytest.mark.asyncio
async def test_closing_generator_cancels_source_task():
    """Closing the public async generator closes its source promptly."""
    source_closed = asyncio.Event()

    async def source():
        try:
            while True:
                await asyncio.sleep(0.01)
                yield 1
        finally:
            source_closed.set()

    batches = async_batcher(source(), size=1, maxsize=1)
    assert await anext(batches) == [1]
    await batches.aclose()
    assert source_closed.is_set()


@pytest.mark.asyncio
async def test_closing_metadata_generator_cancels_source_task():
    """The metadata wrapper also closes its internal producer."""
    source_closed = asyncio.Event()

    async def source():
        try:
            while True:
                await asyncio.sleep(0.01)
                yield 1
        finally:
            source_closed.set()

    batches = async_batcher_with_meta(source(), size=1, maxsize=1)
    result = await anext(batches)
    assert result.items == [1]
    await batches.aclose()
    assert source_closed.is_set()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"size": 1.5},
        {"size": True},
        {"size": 1, "min_size": 1.5},
        {"size": 1, "min_size": True},
        {"size": 1, "timeout": math.inf},
        {"size": 1, "timeout": math.nan},
        {"size": 1, "timeout": 10**1000},
        {"size": 1, "maxsize": 1.5},
        {"size": 1, "maxsize": True},
    ],
)
@pytest.mark.asyncio
async def test_rejects_invalid_limit_values(kwargs):
    with pytest.raises(ValueError):
        async for _ in async_batcher(agen([1]), **kwargs):
            pass


@pytest.mark.asyncio
async def test_bounded_queue_yields_all_items():
    """All items are delivered correctly with a bounded queue (maxsize > 0)."""
    result = await collect(async_batcher(agen(range(10)), size=3, maxsize=2))
    assert result == [[0, 1, 2], [3, 4, 5], [6, 7, 8], [9]]


@pytest.mark.asyncio
async def test_bounded_queue_backpressure():
    """Producer blocks when the queue is full, preventing unbounded memory growth."""
    produced: list[int] = []

    async def tracked_source():
        for i in range(8):
            produced.append(i)
            yield i

    consumed: list[int] = []
    async for batch in async_batcher(tracked_source(), size=2, maxsize=2):
        consumed.extend(batch)
        # Producer cannot be more than maxsize items ahead of what we have consumed
        assert len(produced) <= len(consumed) + 2 + 1  # +1 for in-flight item

    assert consumed == list(range(8))


@pytest.mark.asyncio
async def test_cancellation_does_not_hang():
    """Breaking out of the async for loop mid-stream does not hang or leak tasks."""
    async def infinite_gen():
        i = 0
        while True:
            await asyncio.sleep(0.01)
            yield i
            i += 1

    async def consume_two():
        count = 0
        async for _ in async_batcher(infinite_gen(), size=2):
            count += 1
            if count == 2:
                break

    await asyncio.wait_for(consume_two(), timeout=2.0)



@pytest.mark.asyncio
async def test_integer_subclasses_are_accepted_for_async_limits():
    class BatchLimit(IntEnum):
        TWO = 2
        ONE = 1

    batches = await collect(
        async_batcher(
            agen(range(3)),
            size=BatchLimit.TWO,
            min_size=BatchLimit.ONE,
            maxsize=BatchLimit.ONE,
        )
    )
    assert batches == [[0, 1], [2]]


@pytest.mark.asyncio
async def test_metadata_source_exception_flushes_buffer_before_propagating():
    async def broken_gen():
        yield 1
        yield 2
        raise RuntimeError("async source failed")

    batches = async_batcher_with_meta(broken_gen(), size=10)
    result = await anext(batches)
    assert result.items == [1, 2]
    assert result.reason == "final"
    assert result.count == 2
    with pytest.raises(RuntimeError, match="async source failed"):
        await anext(batches)
