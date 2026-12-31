import stat
from typing import TYPE_CHECKING

import pytest

from uv_upx.services.toml import toml_load, toml_save

if TYPE_CHECKING:
    from pathlib import Path

READ_ONLY = 0o444


def test_a_read_only_file_is_refused_and_kept(tmp_path: Path) -> None:
    path = tmp_path / "pyproject.toml"
    _ = path.write_text("a = 1\n")
    data = toml_load(path)
    data["a"] = 2
    path.chmod(READ_ONLY)

    with pytest.raises(PermissionError, match="is read-only"):
        toml_save(path, data)

    assert path.read_text() == "a = 1\n"
    assert stat.S_IMODE(path.stat().st_mode) == READ_ONLY
    assert list(tmp_path.iterdir()) == [path]


def test_an_unchanged_read_only_file_is_passed_over(tmp_path: Path) -> None:
    path = tmp_path / "pyproject.toml"
    _ = path.write_text("a = 1\n")
    path.chmod(READ_ONLY)

    toml_save(path, toml_load(path))

    assert path.read_text() == "a = 1\n"
