"""The runtime version must always match the version being released."""

import re
from importlib.metadata import version
from pathlib import Path

import batchit

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def _pyproject_version() -> str:
    text = PYPROJECT.read_text(encoding="utf-8")
    project = text.split("[project]", 1)[1].split("\n[", 1)[0]
    match = re.search(r'^version\s*=\s*"([^"]+)"', project, re.MULTILINE)
    assert match, "pyproject.toml must declare a static [project] version"
    return match.group(1)


def test_runtime_version_matches_pyproject() -> None:
    assert batchit.__version__ == _pyproject_version()


def test_installed_distribution_matches_pyproject() -> None:
    assert version("batchit") == _pyproject_version()


def test_version_is_stable_semver() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", batchit.__version__)
