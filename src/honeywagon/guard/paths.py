"""Whether a path stays inside the audited project once every link is followed."""

from pathlib import Path


def inside(root: Path, path: Path) -> bool:
    """Say whether the path, with its links resolved, is inside the root.

    Symbolic links and Windows junctions are both followed, because a junction
    is not a symbolic link to Python and would otherwise lead out unseen.
    """
    return path.resolve().is_relative_to(root.resolve())
