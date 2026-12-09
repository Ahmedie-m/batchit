# Changelog

## [0.4.2] - 2026-12-09

### Changed
- Restructure the README around a concise description, installation, a four-mode quick start, API selection, a corrected library comparison, and precise timeout semantics.
- Refresh the AI-assistant reference in llms.txt so its API signatures and failure behavior match the current implementation.
- Improve PyPI project metadata with clearer search terms, project links, and SPDX license metadata.

### Fixed
- Keep the package's public __version__ value aligned with the release version.
- Read __version__ from the installed distribution so pyproject.toml is the single source of the version, with a test and a release-pipeline check that the built sdist, wheel metadata, and installed package all carry the release version before publishing.
- Correct the README comparison: more_itertools.constrained_batches supports weight limits, and drain_queue timeouts are measured from the first item in a batch.

## [0.4.1] - 2026-12-06

### Added
- Automatically release every merge to main by publishing the version declared in pyproject.toml to PyPI and creating a matching GitHub Release.
- Require every pull request to increment the version beyond the latest published tag and add meaningful notes under a new dated changelog section.
- Validate Conventional Commit pull request titles and enforce exactly one commit per pull request.
- Build and validate package distributions on pull requests and pushes to main, with tests across Python 3.10–3.15.

### Fixed
- Evaluate each item's weight exactly once and reject negative, non-finite, or non-numeric weight results.
- Preserve buffered items as a final batch before re-raising synchronous or asynchronous source exceptions.
- Keep async timeout deadlines effective when min_size delays a timeout flush; flush as soon as the minimum is reached.
- Reject invalid fractional, boolean, and non-finite size/timeout/weight limits.
- Preserve equality-based custom sentinel matching in `drain_queue`.
- Accept non-boolean integer subclasses for count and queue limits.
- Preserve buffered items before propagating weight callback failures.

### Compatibility
- Add Python 3.14 and 3.15 to the CI matrix and package classifiers; retain Python 3.10 compatibility.

### Tests
- Expand the test matrix to Python 3.10–3.15.
- Add regressions for weight callback invocation and failure, invalid limits, timeout/minimum-size interaction, source failure flushing (including metadata), sentinel equality, integer subclasses, and async generator cleanup.

All notable changes to this project will be documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.4.0] - 2026-04-01

### Added
- `max_weight` and `weight` parameters on both `batcher` and `async_batcher` — flush when the accumulated `weight(item)` sum reaches `max_weight`. Primary use case: LLM token limits, HTTP byte-size limits, variable-size payload batching.

## [0.3.1] - 2026-03-30

### Changed
- README: outcome-focused title, AI/agent pipeline recipes, why-not-DIY section, roadmap, corrected sync timeout wording

## [0.3.0] - 2026-03-30

### Added
- `async_batcher` gains a `maxsize` parameter for bounded internal queue and backpressure support — `maxsize=0` (default) preserves existing unbounded behaviour

## [0.2.0] - 2026-03-30

### Fixed
- `async_batcher` now propagates exceptions raised by the source — previously they were silently swallowed

### Added
- `py.typed` marker (PEP 561) — mypy and pyright now use inline types
- Python 3.13 support — tested in CI and declared in classifiers
- `tests/test_kafka.py` — sync and async Kafka consumer pattern tests
- `tests/test_db.py` — database cursor and file iterator pattern tests
- `llms.txt` — structured API reference for AI coding assistants

### Changed
- Expanded PyPI classifiers and keywords for better discoverability
- CI now tests against Python 3.10, 3.11, 3.12, and 3.13

## [0.1.0] - 2026-03-30

### Added
- `batcher()` — batch any sync iterable by count, elapsed time, or both
- `async_batcher()` — batch any async iterable with real-time timeout support
- 30 tests covering size-only, timeout-only, and combined flush modes
