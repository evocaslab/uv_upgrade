"""The rules of `docs_extra/boundaries.md`, read from the source text (`dossier check` runs this file)."""

import ast
from pathlib import Path
from typing import Final

_PACKAGE: Final = Path(__file__).parents[1]
_RUN_UV: Final = "services/run_uv_related/"
_TOML_WRITER: Final = "services/toml/functions.py"
_FILE_REPLACER: Final = "services/toml/replace_file.py"
_FILE_REPLACER_MODULE: Final = "uv_upx.services.toml.replace_file"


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


def _opens_for_writing(node: ast.AST) -> bool:
    """`open(…, "w")` or `path.open("xb")`: any mode that can change the file."""
    if not isinstance(node, ast.Call):
        return False
    if isinstance(node.func, ast.Attribute) and node.func.attr == "open":
        modes = node.args[:1]
    elif isinstance(node.func, ast.Name) and node.func.id == "open":
        modes = node.args[1:2]
    else:
        return False
    modes = [*modes, *(keyword.value for keyword in node.keywords if keyword.arg == "mode")]
    return any(
        isinstance(mode, ast.Constant) and isinstance(mode.value, str) and bool(set("wax+") & set(mode.value))
        for mode in modes
    )


def _writes_files(tree: ast.Module) -> bool:
    return any(
        (isinstance(node, ast.Attribute) and node.attr in {"write_text", "write_bytes"}) or _opens_for_writing(node)
        for node in ast.walk(tree)
    )


def test_uv_is_only_run_through_run_uv_related() -> None:
    offenders = [
        name for name, tree in _sources().items() if "subprocess" in _imported(tree) and not name.startswith(_RUN_UV)
    ]

    assert offenders == []


def test_files_are_only_written_by_the_toml_writer() -> None:
    """So nothing but a `pyproject.toml` rewrite can write: the lock file is uv's."""
    sources = _sources()

    assert [name for name, tree in sources.items() if _writes_files(tree)] == [_FILE_REPLACER]
    assert [name for name, tree in sources.items() if _FILE_REPLACER_MODULE in _imported(tree)] == [_TOML_WRITER]
