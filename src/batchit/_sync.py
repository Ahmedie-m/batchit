"""Synchronous iterator batcher."""

from __future__ import annotations

import math
import time
from numbers import Integral
from collections.abc import Callable, Generator, Iterable
from dataclasses import dataclass
from typing import Generic, Literal, TypeVar

T = TypeVar("T")


@dataclass
class BatchResult(Generic[T]):
    """A batch paired with metadata about why and when it was flushed."""

    items: list[T]
    reason: Literal["size", "weight", "timeout", "final"]
    count: int
    age: float


def _is_integer(value: object) -> bool:
    """Return whether value is an integer count, excluding booleans."""
    return isinstance(value, Integral) and not isinstance(value, bool)


def _is_finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _validate(size, timeout, max_weight, weight, min_size: int) -> None:
    if weight is not None and not callable(weight):
        raise ValueError("'weight' must be callable.")
    if (max_weight is None) != (weight is None):
        raise ValueError("'max_weight' and 'weight' must be provided together.")
    if size is None and timeout is None and max_weight is None:
        raise ValueError(
            "At least one of 'size', 'timeout', or 'max_weight' must be provided."
        )
    if size is not None and (not _is_integer(size) or size < 1):
        raise ValueError("'size' must be a positive integer.")
    if timeout is not None and (
        not _is_finite_number(timeout) or timeout <= 0
    ):
        raise ValueError("'timeout' must be a finite positive number.")
    if max_weight is not None and (
        not _is_finite_number(max_weight) or max_weight <= 0
    ):
        raise ValueError("'max_weight' must be a finite positive number.")
    if not _is_integer(min_size) or min_size < 0:
        raise ValueError("'min_size' must be a non-negative integer.")


def _item_weight(weight: Callable[[T], float], item: T) -> float:
    """Evaluate and validate an item's weight exactly once."""
    value = weight(item)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("weight(item) must return a finite non-negative number.")
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError("weight(item) must return a finite non-negative number.") from exc
    if not math.isfinite(value) or value < 0:
        raise ValueError("weight(item) must return a finite non-negative number.")
    return value


def _batcher_impl(
    iterable: Iterable[T], *, size: int | None, timeout: float | None,
    max_weight: float | None, weight: Callable[[T], float] | None, min_size: int,
) -> Generator[tuple[list[T], Literal["size", "weight", "timeout", "final"], float], None, None]:
    """Core batching loop. Yields (batch, reason, age) tuples."""
    buf: list[T] = []
    current_weight = 0.0
    batch_start: float | None = None
    iterator = iter(iterable)

    while True:
        try:
            item = next(iterator)
        except StopIteration:
            break
        except Exception:
            # Preserve consumed items before propagating a source failure.
            if buf:
                yield buf, "final", time.monotonic() - batch_start  # type: ignore[operator]
            raise

        now = time.monotonic()
        try:
            item_weight = _item_weight(weight, item) if weight is not None else 0.0
        except Exception:
            # Preserve previously buffered items if weight calculation fails.
            if buf:
                yield buf, "final", time.monotonic() - batch_start  # type: ignore[operator]
            raise

        # Check before appending, so a batch cannot exceed the budget.
        if max_weight is not None and buf:
            if current_weight + item_weight > max_weight:
                yield buf, "weight", now - batch_start  # type: ignore[operator]
                buf = []
                current_weight = 0.0
                batch_start = None

        if not buf:
            batch_start = now
        buf.append(item)
        current_weight += item_weight

        size_full = size is not None and len(buf) >= size
        timed_out = (
            timeout is not None
            and (now - batch_start) >= timeout  # type: ignore[operator]
            and len(buf) >= min_size
        )
        if size_full or timed_out:
            reason: Literal["size", "weight", "timeout", "final"] = (
                "size" if size_full else "timeout"
            )
            yield buf, reason, now - batch_start  # type: ignore[operator]
            buf = []
            current_weight = 0.0
            batch_start = None

    if buf:
        yield buf, "final", time.monotonic() - batch_start  # type: ignore[operator]


def batcher(
    iterable: Iterable[T], *, size: int | None = None, timeout: float | None = None,
    max_weight: float | None = None, weight: Callable[[T], float] | None = None,
    min_size: int = 0,
) -> Generator[list[T], None, None]:
    """Batch an iterable by count, elapsed time, and/or cumulative weight.

    Weight callbacks run once per item and must return finite, non-negative
    numbers. If the source or weight callback raises, previously buffered items
    are yielded as a final batch before the original exception is re-raised. The
    item whose weight callback failed is not included. min_size gates timeout
    flushes only; size and weight flushes always fire.
    """
    _validate(size, timeout, max_weight, weight, min_size)
    for batch, _reason, _age in _batcher_impl(
        iterable, size=size, timeout=timeout, max_weight=max_weight,
        weight=weight, min_size=min_size,
    ):
        yield batch


def batcher_with_meta(
    iterable: Iterable[T], *, size: int | None = None, timeout: float | None = None,
    max_weight: float | None = None, weight: Callable[[T], float] | None = None,
    min_size: int = 0,
) -> Generator[BatchResult[T], None, None]:
    """Like batcher but yields BatchResult metadata."""
    _validate(size, timeout, max_weight, weight, min_size)
    for batch, reason, age in _batcher_impl(
        iterable, size=size, timeout=timeout, max_weight=max_weight,
        weight=weight, min_size=min_size,
    ):
        yield BatchResult(items=batch, reason=reason, count=len(batch), age=age)


def batch_by_size(iterable: Iterable[T], size: int) -> Generator[list[T], None, None]:
    """Batch iterable by item count only."""
    return batcher(iterable, size=size)


def batch_by_timeout(iterable: Iterable[T], timeout: float) -> Generator[list[T], None, None]:
    """Batch iterable by elapsed time only."""
    return batcher(iterable, timeout=timeout)
