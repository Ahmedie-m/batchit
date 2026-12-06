"""asyncio.Queue draining with size/timeout flushing."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import TypeVar

from batchit._sync import _is_finite_number, _is_integer

T = TypeVar("T")

#: Put a value equal to this sentinel into a queue to signal end of stream.
STOP: object = object()


async def drain_queue(
    queue: asyncio.Queue[T],
    *,
    size: int | None = None,
    timeout: float | None = None,
    sentinel: object = STOP,
) -> AsyncGenerator[list[T], None]:
    """Drain an asyncio.Queue into batches with size/timeout flushing.

    The sentinel is detected using equality. The sentinel is consumed but
    never included in a batch.
    """
    if size is None and timeout is None:
        raise ValueError("At least one of 'size' or 'timeout' must be provided.")
    if size is not None and (not _is_integer(size) or size < 1):
        raise ValueError("'size' must be a positive integer.")
    if timeout is not None and (
        not _is_finite_number(timeout) or timeout <= 0
    ):
        raise ValueError("'timeout' must be a finite positive number.")

    buf: list[T] = []
    batch_deadline: float | None = None
    loop = asyncio.get_running_loop()

    while True:
        if timeout is not None and batch_deadline is not None:
            wait: float | None = batch_deadline - loop.time()
            if wait <= 0:
                if buf:
                    yield buf
                    buf = []
                batch_deadline = None
                continue
        else:
            wait = timeout

        try:
            item: object = await asyncio.wait_for(queue.get(), timeout=wait)
        except asyncio.TimeoutError:
            if buf:
                yield buf
                buf = []
            batch_deadline = None
            continue

        if item == sentinel:
            if buf:
                yield buf
            break

        if not buf and timeout is not None:
            batch_deadline = loop.time() + timeout

        buf.append(item)  # type: ignore[arg-type]

        if size is not None and len(buf) >= size:
            yield buf
            buf = []
            batch_deadline = None
