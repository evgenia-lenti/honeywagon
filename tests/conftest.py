import os
from collections.abc import Callable
from pathlib import Path

import pytest

from honeywagon.files import Project, load_project

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"
FIXTURE_NAMES = sorted(
    path.parent.name for path in FIXTURES_DIR.glob("*/expected.json")
)

ProjectMaker = Callable[[dict[str, str]], Project]


def fixture_project(name: str) -> Path:
    return FIXTURES_DIR / name / "project"


def link_folder(link: Path, target: Path) -> None:
    """Make a folder link that any user may create on this system.

    On Windows a symbolic link needs extra rights, a junction does not, and both
    lead to another folder in the same way.
    """
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make any test that reaches for the network fail, loudly."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("a test tried to use the network")

    monkeypatch.setattr("urllib.request.urlopen", refuse)


@pytest.fixture
def make_project(tmp_path: Path) -> ProjectMaker:
    """Build a small project in a temporary folder from {path: content}."""

    def make(files: dict[str, str]) -> Project:
        for path, content in files.items():
            target = tmp_path / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return load_project(tmp_path)

    return make
