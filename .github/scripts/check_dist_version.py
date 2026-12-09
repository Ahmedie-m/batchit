"""Fail unless every built distribution carries the version in pyproject.toml.

Run after ``python -m build``. Checks the sdist and wheel file names, the
wheel's METADATA, and the ``batchit.__version__`` seen by a fresh install of
the wheel, so a release can never ship with a stale or mismatched version.
"""

import re
import subprocess
import sys
import tempfile
import tomllib
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "dist"


def fail(message: str) -> None:
    raise SystemExit(f"Version check failed: {message}")


def main() -> None:
    expected = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    if len(sys.argv) > 1 and sys.argv[1] != expected:
        fail(f"release version {sys.argv[1]!r} differs from pyproject.toml {expected!r}")

    sdists = sorted(DIST.glob("*.tar.gz"))
    wheels = sorted(DIST.glob("*.whl"))
    if [p.name for p in sdists] != [f"batchit-{expected}.tar.gz"]:
        fail(f"expected sdist batchit-{expected}.tar.gz, found {[p.name for p in sdists]}")
    if len(wheels) != 1 or not wheels[0].name.startswith(f"batchit-{expected}-"):
        fail(f"expected one batchit-{expected} wheel, found {[p.name for p in wheels]}")

    with zipfile.ZipFile(wheels[0]) as wheel:
        metadata = wheel.read(f"batchit-{expected}.dist-info/METADATA").decode()
    match = re.search(r"^Version: (.+)$", metadata, re.MULTILINE)
    if not match or match.group(1).strip() != expected:
        fail(f"wheel METADATA version is {match and match.group(1)!r}, expected {expected!r}")

    with tempfile.TemporaryDirectory() as env_dir:
        venv.create(env_dir, with_pip=True)
        python = Path(env_dir) / ("Scripts" if sys.platform == "win32" else "bin") / "python"
        subprocess.run(
            [str(python), "-m", "pip", "install", "-q", "--no-deps", str(wheels[0])],
            check=True,
        )
        installed = subprocess.run(
            [str(python), "-I", "-c", "import batchit; print(batchit.__version__)"],
            check=True, capture_output=True, text=True, cwd=env_dir,
        ).stdout.strip()
    if installed != expected:
        fail(f"installed batchit.__version__ is {installed!r}, expected {expected!r}")

    print(f"Distributions, metadata, and runtime version all report {expected}.")


if __name__ == "__main__":
    main()
