<h1 align="center">batchit</h1>
<p align="center"><strong>Batch Python iterators, async streams, and asyncio queues by item count, elapsed time, or cumulative weight.</strong></p>

<p align="center">
  <a href="https://pypi.org/project/batchit/"><img src="https://img.shields.io/pypi/v/batchit.svg" alt="PyPI version"></a>
  <a href="https://pypi.org/project/batchit/"><img src="https://img.shields.io/pypi/pyversions/batchit.svg" alt="Supported Python versions"></a>
  <a href="https://github.com/Ahmedie-m/batchit/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-7c3aed.svg" alt="MIT License"></a>
  <a href="https://github.com/Ahmedie-m/batchit/actions/workflows/ci.yml"><img src="https://github.com/Ahmedie-m/batchit/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
</p>

batchit is a small, dependency-free Python library for batching synchronous iterators and asynchronous streams. Flush on count, time, or a custom weight budget (tokens, bytes, any cost) without writing your own buffering, timeout, and queue-management code.

## Quick start

```bash
python -m pip install batchit
```

```python
from batchit import batcher, async_batcher, drain_queue

# Sync: flush every 100 items, or when the next item shows 5 s have passed.
for batch in batcher(source, size=100, timeout=5.0):
    db.bulk_insert(batch)

# Async: flush every 100 items, or 5 s after the first item even if the source goes quiet.
async for batch in async_batcher(async_source, size=100, timeout=5.0):
    await db.bulk_insert(batch)

# Weighted: flush before the next item would exceed a 4096-token budget.
for batch in batcher(prompts, max_weight=4096, weight=count_tokens):
    llm.generate(batch)

# Queue draining: flush every 50 items, or 2 s after the first item in the batch.
async for batch in drain_queue(queue, size=50, timeout=2.0):
    await sink.write(batch)
```

The source iterables, queue, database client, LLM client, and token-counting function come from your application.

## What batchit handles

- **Count-based batching**: flush after a maximum number of items.
- **Time-based batching**: flush once a batch has been accumulating for a configured interval.
- **Weighted batching**: cap the combined weight of a batch, for LLM token budgets, HTTP byte limits, or custom payload costs.
- **Sync and async APIs**: the same batching model for regular and asynchronous iterables.
- **Async queue draining**: batch directly from an `asyncio.Queue`.
- **Backpressure**: bound the internal queue used by `async_batcher`.
- **Flush metadata**: see why a batch was emitted, how many items it holds, and how long it accumulated.
- **Safe final flushes**: buffered items are yielded before source or weight-callback exceptions are re-raised.

No runtime dependencies. Python 3.10+. Fully typed with a PEP 561 `py.typed` marker.

## Why not just write this yourself?

You could; it is not a lot of code. But these are the details you would need to get right:

- **Sync and async** variants with consistent semantics
- **Partial final batch** always flushed, never silently dropped
- **Timeout measured from the first item** in the batch, not from the last flush or wall clock
- **Async timeout fires independently** of item delivery, not only when the next item arrives
- **Weight-based flushing** for token budgets, byte limits, or any custom metric
- **Queue draining** for producer/consumer patterns with `asyncio.Queue`
- **Flush metadata** (`reason`, `age`, `count`) for observability and adaptive logic
- **Backpressure** via a bounded internal queue
- **Source failure handling** that flushes buffered items before propagating the exception
- **PEP 561 typing** so your IDE and type checker understand the API
- **Tested** across Python 3.10 to 3.15

`pip install batchit` and move on.

## How batchit compares

| | Count limit | Weight limit | Time limit | Async | Queue drain | Backpressure | Dependencies |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `batchit` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | none |
| `itertools.batched` (3.12+) | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | stdlib |
| `more_itertools.batched` | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | 1 |
| `more_itertools.constrained_batches` | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | 1 |
| hand-rolled | maybe | maybe | maybe | maybe | maybe | maybe | none |

For simple synchronous fixed-size chunks, `itertools.batched()` or `more_itertools.batched()` may be all you need, and `more_itertools.constrained_batches()` covers synchronous size/weight limits. batchit is for streams that also need time-based flushing, real async timeouts, queue draining, bounded async buffering, or flush metadata, as in Kafka consumers, database cursors, API result streams, and LLM or agent pipelines.

## Choose an API

| API | Input | Batching options | Yields |
|---|---|---|---|
| `batcher` | `Iterable[T]` | count, timeout, weight | `list[T]` |
| `batcher_with_meta` | `Iterable[T]` | count, timeout, weight | `BatchResult[T]` |
| `async_batcher` | `AsyncIterable[T]` | count, timeout, weight, backpressure | `list[T]` |
| `async_batcher_with_meta` | `AsyncIterable[T]` | count, timeout, weight, backpressure | `BatchResult[T]` |
| `drain_queue` | `asyncio.Queue[T]` | count, timeout, sentinel | `list[T]` |

## Timeout behavior

Timeout behavior differs between synchronous iterators and asynchronous streams.

| Behavior | `batcher` (sync) | `async_batcher` (async) | `drain_queue` |
|---|---|---|---|
| Timer starts | When the first item enters an empty batch | When the first item enters an empty batch | When the first item enters an empty batch |
| How the timeout fires | Checked when the next item arrives | Independently of item delivery | Independently of item delivery |
| If the source goes quiet | Waits for another item before it can flush | Flushes the pending batch at the deadline | Flushes the pending batch at the deadline |
| Item arriving after the deadline | Included in the batch that triggers the flush | Starts the next batch | Starts the next batch |

**Rule of thumb:** use `batcher` for ordinary synchronous iteration where the source drives progress. Use `async_batcher` when the timeout must fire even while an async source is idle. Use `drain_queue` when you already have an `asyncio.Queue`.

## Weight limits and minimum batch size

`max_weight` and `weight` must be supplied together:

```python
for batch in batcher(prompts, max_weight=4096, weight=count_tokens):
    send_to_model(batch)

# Combined weight + size + timeout
for batch in batcher(records, size=100, max_weight=1_000_000, weight=len, timeout=10.0):
    upload(batch)
```

The weight callback is evaluated exactly once per item and must return a finite, non-negative number. Before appending an item, batchit checks whether it would push the current batch over `max_weight`; if so, the current batch is emitted first. An item that is itself heavier than the limit is emitted alone.

`min_size` gates **timeout flushes only**. Size- and weight-triggered flushes are unaffected. For async streams, if the timeout expires before `min_size` items arrive, the batch flushes as soon as a later item brings it to the minimum. If the source ends first, the remaining items are emitted as the final batch.

## Flush metadata

Use the metadata variants to see why batches are emitted:

```python
from batchit import batcher_with_meta

for result in batcher_with_meta(source, size=100, timeout=5.0):
    print(result.reason, result.count, result.age)
    process(result.items)
```

`BatchResult[T]` contains:

| Field | Type | Meaning |
|---|---|---|
| `items` | `list[T]` | The emitted batch |
| `reason` | `"size" \| "weight" \| "timeout" \| "final"` | Why the batch was flushed |
| `count` | `int` | Number of items in the batch |
| `age` | `float` | Seconds since the first item entered the batch |

The same metadata is available asynchronously through `async_batcher_with_meta`.

## Common patterns

### Kafka consumer

```python
from kafka import KafkaConsumer
from batchit import batcher

consumer = KafkaConsumer("events")
for batch in batcher(consumer, size=500, timeout=10.0):
    db.bulk_insert([message.value for message in batch])
    consumer.commit()
```

### Database cursor

```python
cursor.execute("SELECT * FROM events")
for batch in batcher(cursor, size=1000):
    warehouse.insert_many(batch)
```

### LLM token budgets

```python
def count_tokens(text: str) -> float:
    return len(text.split())  # or use tiktoken

for batch in batcher(prompts, max_weight=4096, weight=count_tokens):
    responses = llm.generate(batch)
```

### Embedding pipeline

```python
async for batch in async_batcher(document_stream(), size=96, timeout=2.0):
    vectors = await embed(batch)
    await vector_store.upsert(vectors)
```

### Agent tool results to Postgres

```python
async for batch in async_batcher(tool_outputs(), size=50, timeout=1.0):
    await conn.executemany("INSERT INTO tool_results VALUES ($1, $2)", batch)
```

### Backpressure for a fast producer

```python
# The producer blocks once 200 items are waiting to be batched.
async for batch in async_batcher(fast_source, size=50, timeout=2.0, maxsize=200):
    await slow_downstream(batch)
```

### Trace and log events to an observability backend

```python
async for batch in async_batcher(event_stream(), size=500, timeout=5.0, maxsize=1000):
    await telemetry.ingest(batch)
```

### Adaptive flushing with metadata

```python
for result in batcher_with_meta(source, size=100, timeout=5.0, max_weight=4096, weight=len):
    if result.reason == "timeout" and result.count < 10:
        metrics.increment("small_timeout_batch")
    process(result.items)
```

### Producer/consumer queue draining

```python
import asyncio
from batchit import drain_queue, STOP

queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=1000)

async def producer():
    async for event in event_source():
        await queue.put(event)
    await queue.put(STOP)

async def consumer():
    async for batch in drain_queue(queue, size=50, timeout=2.0):
        await api.bulk_submit(batch)

await asyncio.gather(producer(), consumer())
```

### Web crawler bulk submit

```python
for batch in batcher(crawler.records(), size=200, timeout=10.0):
    api.bulk_submit(batch)
```

## API reference

### `batcher(iterable, *, size=None, timeout=None, max_weight=None, weight=None, min_size=0)`

Batch any synchronous `Iterable[T]`. Yields `list[T]`.

### `batcher_with_meta(iterable, *, size=None, timeout=None, max_weight=None, weight=None, min_size=0)`

Same batching behavior as `batcher`, but yields `BatchResult[T]`.

### `async_batcher(aiterable, *, size=None, timeout=None, max_weight=None, weight=None, min_size=0, maxsize=0)`

Batch an `AsyncIterable[T]`. Yields `list[T]`. `maxsize=0` leaves the internal queue unbounded; a positive `maxsize` bounds queued items and applies backpressure to the producer.

### `async_batcher_with_meta(aiterable, *, size=None, timeout=None, max_weight=None, weight=None, min_size=0, maxsize=0)`

Same batching behavior as `async_batcher`, but yields `BatchResult[T]`.

### `drain_queue(queue, *, size=None, timeout=None, sentinel=STOP)`

Drain an `asyncio.Queue` into batches. The default `STOP` sentinel marks the end of the stream and is consumed without being included in a batch. Pass a custom value with `sentinel=...`; sentinel matching uses equality.

### Convenience aliases

- `batch_by_size(iterable, size)`: same as `batcher(iterable, size=size)`.
- `batch_by_timeout(iterable, timeout)`: same as `batcher(iterable, timeout=timeout)`.

### Parameter reference

| Parameter | Applies to | Meaning |
|---|---|---|
| `iterable` / `aiterable` | sync / async batchers | Source iterable or async iterable |
| `queue` | `drain_queue` | Queue to drain |
| `size` | all APIs | Maximum number of items in a batch; a positive integer when supplied |
| `timeout` | all APIs | Positive, finite number of seconds measured from the first item in a batch |
| `max_weight` | batchers | Positive, finite cumulative weight limit; requires `weight` |
| `weight` | batchers | Callable returning a finite, non-negative number per item; requires `max_weight` |
| `min_size` | sync / async batchers | Minimum item count before a timeout flush; default `0` |
| `maxsize` | async batchers | Internal producer queue capacity; `0` means unbounded |
| `sentinel` | `drain_queue` | End-of-stream value; defaults to `STOP` |

At least one of `size`, `timeout`, or `max_weight` is required for the batcher APIs. `drain_queue` requires `size` or `timeout`.

## Error handling and cleanup

- The final partial batch is always emitted when the source ends normally.
- If a source or weight callback raises, any previously buffered items are emitted as a final batch before the original exception is re-raised.
- The item whose weight callback fails is not included in the emitted batch.
- If you stop consuming an `async_batcher` early, close the retained async generator so its producer task is cancelled promptly:

```python
batches = async_batcher(async_source, size=100)
try:
    async for batch in batches:
        if should_stop(batch):
            break
finally:
    await batches.aclose()
```

## Tests

The test suite is organised by use case:

| File | What it covers |
|---|---|
| `tests/test_sync.py` | Core sync batcher behaviour |
| `tests/test_async.py` | Core async batcher behaviour |
| `tests/test_weight.py` | Weighted batching (`max_weight`, `min_size`), sync and async |
| `tests/test_drain_queue.py` | Queue draining (`drain_queue`, `STOP`) |
| `tests/test_kafka.py` | Kafka consumer patterns (sync and async) |
| `tests/test_db.py` | Database cursor and file iterator patterns |

## Compatibility

- Python 3.10+
- Tested in CI on Python 3.10 to 3.15
- Zero runtime dependencies
- PEP 561 type information included

## Contributing

Issues and pull requests are welcome. See the [contributing guide](https://github.com/Ahmedie-m/batchit/blob/main/CONTRIBUTING.md).

## License

MIT. See the [license file](https://github.com/Ahmedie-m/batchit/blob/main/LICENSE).

---

For a compact, AI-assistant-friendly API reference, see [`llms.txt`](https://raw.githubusercontent.com/Ahmedie-m/batchit/main/llms.txt).
