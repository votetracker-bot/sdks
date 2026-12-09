from __future__ import annotations

import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

import votetracker

ROOT = Path(__file__).parents[1]


def loaded_modules(statement: str) -> set[str]:
    output = subprocess.run(  # noqa: S603
        [sys.executable, "-c", f"import sys; {statement}; print(*sys.modules)"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return {name.partition(".")[0] for name in output.split()}


def test_webhooks_import_no_http_client_or_framework() -> None:
    modules = loaded_modules("import votetracker.webhooks")

    assert modules.isdisjoint({"httpx2", "starlette", "aiohttp", "flask"})


def test_client_is_importable_from_the_package_root() -> None:
    assert "httpx2" in loaded_modules("from votetracker import VoteTracker")


def test_version_matches_the_project_metadata() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]

    assert votetracker.__version__ == project["version"]


def test_unknown_attribute_raises() -> None:
    with pytest.raises(AttributeError, match="nope"):
        votetracker.nope  # noqa: B018


def test_wheel_ships_the_type_marker_and_no_tests(tmp_path: Path) -> None:
    subprocess.run(  # noqa: S603
        ["uv", "build", "--wheel", "--out-dir", str(tmp_path)],  # noqa: S607
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    [wheel] = tmp_path.glob("*.whl")
    names = zipfile.ZipFile(wheel).namelist()

    assert "votetracker/py.typed" in names
    assert "votetracker/_generated/models.py" in names
    assert all(name.startswith(("votetracker/", "votetracker-")) for name in names)
