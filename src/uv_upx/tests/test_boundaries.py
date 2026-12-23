"""The rules of `docs_extra/boundaries.md`, read from the source text (`dossier check` runs this file)."""

import ast
from pathlib import Path
from typing import Final

_PACKAGE: Final = Path(__file__).parents[1]
_RUN_UV: Final = "services/run_uv_related/"
_TOML_WRITER: Final = "services/toml/functions.py"


def _sources() -> dict[str, ast.Module]:
    paths = (path for path in _PACKAGE.rglob("*.py") if "tests" not in path.parts)
    return {path.relative_to(_PACKAGE).as_posix(): ast.parse(path.read_text(encoding="utf-8")) for path in paths}


def _imported(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def _writes_files(tree: ast.Module) -> bool:
    return any(
        isinstance(node, ast.Attribute) and node.attr in {"write_text", "write_bytes"} for node in ast.walk(tree)
    )


def test_uv_is_only_run_through_run_uv_related() -> None:
    offenders = [
        name for name, tree in _sources().items() if "subprocess" in _imported(tree) and not name.startswith(_RUN_UV)
    ]

    assert offenders == []


def test_files_are_only_written_by_the_toml_writer() -> None:
    """So nothing but a `pyproject.toml` rewrite can write: the lock file is uv's."""
    assert [name for name, tree in _sources().items() if _writes_files(tree)] == [_TOML_WRITER]
