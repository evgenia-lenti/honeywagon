"""Paths stay inside the project only once every link has been followed."""

from pathlib import Path

import pytest
from conftest import link_folder

from honeywagon.files import load_project
from honeywagon.guard.paths import inside


@pytest.fixture
def root(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / "src" / "server.py").write_text("x = 1\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "notes.md").write_text("private\n", encoding="utf-8")
    return project


def test_file_of_the_project_is_inside(root: Path) -> None:
    assert inside(root, root / "src" / "server.py")


def test_root_itself_is_inside(root: Path) -> None:
    assert inside(root, root)


def test_parent_folder_is_outside(root: Path) -> None:
    assert not inside(root, root / ".." / "outside" / "notes.md")


def test_path_that_comes_back_inside_is_inside(root: Path) -> None:
    assert inside(root, root / "src" / ".." / "src" / "server.py")


def test_folder_next_to_the_project_with_a_longer_name_is_outside(
    root: Path,
) -> None:
    neighbour = root.parent / f"{root.name}-copy"
    neighbour.mkdir()

    assert not inside(root, neighbour)


def test_file_behind_a_folder_link_to_outside_is_outside(root: Path) -> None:
    link_folder(root / "docs", root.parent / "outside")

    assert not inside(root, root / "docs" / "notes.md")


def test_file_behind_a_folder_link_inside_is_inside(root: Path) -> None:
    link_folder(root / "code", root / "src")

    assert inside(root, root / "code" / "server.py")


def test_project_reader_does_not_follow_a_folder_link_to_outside(
    root: Path,
) -> None:
    link_folder(root / "docs", root.parent / "outside")

    project = load_project(root)

    assert [file.path for file in project.files] == ["src/server.py"]
    assert [(item.what, item.reason) for item in project.not_read] == [
        ("docs", "symlinked_folder")
    ]
