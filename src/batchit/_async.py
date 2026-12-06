"""Asynchronous iterator batcher."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable, Callable
from typing import TypeVar

from batchit._sync import BatchResult, _is_integer, _item_weight, _validate

T = TypeVar("T")

_DONE = object()


class _Error:
    """Wrap an exception raised by the source so the consumer can re-raise it."""

    __slots__ = ("exc",)

    def __init__(self, exc: BaseException) -> None:
        self.exc = exc


async def _async_batcher_impl(
    aiterable: AsyncIterable[T],
    *,
    size: int | None,
    timeout: float | None,
    max_weight: float | None,
    weight: Callable[[T], float] | None,
    min_size: int,
    maxsize: int,
) -> AsyncGenerator[tuple[list[T], str, float], None]:
    """Core async batching loop. Yields (batch, reason, age) tuples."""
    queue: asyncio.Queue[object] = asyncio.Queue(maxsize=maxsize)

    async def _producer() -> None:
        try:
            async for item in aiterable:
                await queue.put(item)
            await queue.put(_DONE)
        except Exception as exc:
            await queue.put(_Error(exc))

    task = asyncio.create_task(_producer())
    buf: list[T] = []
    current_weight = 0.0
    batch_deadline: float | None = None
    batch_start: float | None = None
    timeout_elapsed = False
    loop = asyncio.get_running_loop()

    try:
        while True:
            if timeout is not None and batch_deadline is not None:
                wait: float | None = batch_deadline - loop.time()
                if wait <= 0:
                    if buf and len(buf) >= min_size:
                        age = loop.time() - batch_start  # type: ignore[operator]
                        yield buf, "timeout", age
                        buf = []
                        current_weight = 0.0
                        batch_start = None
                        timeout_elapsed = False
                    else:
                        # Keep the deadline elapsed. Flush as soon as min_size is met.
                        timeout_elapsed = True
                    batch_deadline = None
                    continue
            else:
                wait = None if timeout_elapsed else timeout

            try:
                item = await asyncio.wait_for(queue.get(), timeout=wait)
            except asyncio.TimeoutError:
                if buf and len(buf) >= min_size:
                    age = loop.time() - batch_start  # type: ignore[operator]
                    yield buf, "timeout", age
                    buf = []
                    current_weight = 0.0
                    batch_start = None
                    timeout_elapsed = False
                elif buf:
                    timeout_elapsed = True
                batch_deadline = None
                continue

            if item is _DONE:
                if buf:
                    yield buf, "final", loop.time() - batch_start  # type: ignore[operator]
                break

            if isinstance(item, _Error):
                if buf:
                    yield buf, "final", loop.time() - batch_start  # type: ignore[operator]
                raise item.exc

            try:
                item_weight = _item_weight(weight, item) if weight is not None else 0.0
            except Exception:
                # Preserve previously buffered items if weight calculation fails.
                if buf:
                    yield buf, "final", loop.time() - batch_start  # type: ignore[operator]
                raise

            # Check before appending, so a batch cannot exceed the budget.
            if max_weight is not None and buf:
                if current_weight + item_weight > max_weight:
                    age = loop.time() - batch_start  # type: ignore[operator]
                    yield buf, "weight", age
                    buf = []
                    current_weight = 0.0
                    batch_start = None
                    batch_deadline = None
                    timeout_elapsed = False

            if not buf:
                batch_start = loop.time()
                if timeout is not None:
                    batch_deadline = batch_start + timeout

            buf.append(item)  # type: ignore[arg-type]
            current_weight += item_weight

            size_full = size is not None and len(buf) >= size
            timed_out = timeout_elapsed and len(buf) >= min_size
            if size_full or timed_out:
                age = loop.time() - batch_start  # type: ignore[operator]
                reason = "size" if size_full else "timeout"
                yield buf, reason, age
                buf = []
                current_weight = 0.0
                batch_start = None
                batch_deadline = None
                timeout_elapsed = False

    finally:
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass


async def async_batcher(
    aiterable: AsyncIterable[T],
    *,
    size: int | None = None,
    timeout: float | None = None,
    max_weight: float | None = None,
    weight: Callable[[T], float] | None = None,
    min_size: int = 0,
    maxsize: int = 0,
) -> AsyncGenerator[list[T], None]:
    """Batch an async iterable by count, elapsed time, and/or cumulative weight.

    A background producer feeds an internal queue. Timeouts fire independently
    of source delivery; maxsize=0 is unbounded and positive values apply
    backpressure.

    min_size gates timeout flushes only. If the deadline expires before the
    minimum is reached, the batch flushes as soon as a later item brings it to
    min_size. Size and weight flushes are never gated by min_size.

    If the source or weight callback raises, previously buffered items are
    yielded as a final batch before the original exception is re-raised. The
    item whose weight callback failed is not included. Explicitly close the
    async generator with await batches.aclose() when stopping iteration early.
    Weight callbacks run once per item and must return finite, non-negative
    numbers. An individually overweight item is emitted alone.
    """
    _validate(size, timeout, max_weight, weight, min_size)
    if not _is_integer(maxsize) or maxsize < 0:
        raise ValueError("'maxsize' must be a non-negative integer.")
    batches = _async_batcher_impl(
        aiterable,
        size=size,
        timeout=timeout,
        max_weight=max_weight,
        weight=weight,
        min_size=min_size,
        maxsize=maxsize,
    )
    try:
        async for batch, _reason, _age in batches:
            yield batch
    finally:
        await batches.aclose()


async def async_batcher_with_meta(
    aiterable: AsyncIterable[T],
    *,
    size: int | None = None,
    timeout: float | None = None,
    max_weight: float | None = None,
    weight: Callable[[T], float] | None = None,
    min_size: int = 0,
    maxsize: int = 0,
) -> AsyncGenerator[BatchResult[T], None]:
    """Like async_batcher but yields BatchResult metadata."""
    _validate(size, timeout, max_weight, weight, min_size)
    if type(maxsize) is not int or maxsize < 0:
        raise ValueError("'maxsize' must be a non-negative integer.")
    batches = _async_batcher_impl(
        aiterable,
        size=size,
        timeout=timeout,
        max_weight=max_weight,
        weight=weight,
        min_size=min_size,
        maxsize=maxsize,
    )
    try:
        async for batch, reason, age in batches:
            yield BatchResult(items=batch, reason=reason, count=len(batch), age=age)
    finally:
        await batches.aclose()
