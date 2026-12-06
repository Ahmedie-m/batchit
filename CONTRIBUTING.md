# Contributing to batchit

Thank you for helping improve batchit.

## Development setup

```bash
git clone https://github.com/Ahmedie-m/batchit.git
cd batchit
python -m pip install -e ".[dev]"
```

## Validation

Run the test suite before opening a pull request:

```bash
pytest
```

CI runs the suite on Python 3.10–3.15 and builds/checks the source distribution and wheel.

## Pull request policy

Every change must be submitted through a pull request targeting `main`. Do not push directly to `main`.

1. Create a focused branch from the latest `main`.
2. Make the change and add or update tests for behaviour changes.
3. Keep the pull request to exactly one commit.
4. Use a Conventional Commit PR title. The title becomes the squash-commit message.
5. Every PR must increment `project.version` in `pyproject.toml` beyond the latest published Git tag.
6. Every PR must add a dated release section at the top of `CHANGELOG.md` matching that exact version, with at least one meaningful bullet describing the change.
7. Ensure all required CI checks pass before merging.

There are no documentation-only exceptions: every merge to `main` is a public release, so every PR needs its own version and release notes.

### Versioning

Use Semantic Versioning:

- `fix:`, `docs:`, `test:`, `ci:`, and `chore:` normally use a patch increment.
- `feat:` normally uses a minor increment.
- A breaking change must use `!` in the Conventional Commit title (for example `feat(api)!: remove the legacy parameter`) and a major version increment.

The PR author declares the version explicitly in `pyproject.toml`; CI checks that it is newer than the latest published tag. The version and changelog date must agree.

### Commit and PR titles

Use Conventional Commits, for example:

```text
feat: add a new batching mode
fix(async): close producer tasks on early exit
docs: clarify timeout semantics
test: cover sentinel equality
ci: validate release metadata
chore(deps): update development dependencies
```

CI enforces valid PR titles and exactly one commit per PR.

## Merging and repository settings

Use squash merging only. Protect `main` with:

- Pull requests required; no direct pushes.
- `CI / Required checks` required before merging.
- Branches required to be up to date before merging.
- Conversation resolution required.
- Force pushes and branch deletion disabled.
- Zero required approvals while the project has a single maintainer.

These GitHub repository settings must be enabled in repository settings in addition to the checks in this repository.

## Automatic releases

Every successful push to `main` triggers the release workflow. It validates the package version and matching dated changelog section, tests on Python 3.10–3.15, builds and validates the wheel and source distribution, publishes to PyPI using Trusted Publishing, then creates the matching GitHub Release and version tag.

There is no separate manual release step. A main commit that cannot be released is a failed main pipeline and must be fixed before further changes are merged.
