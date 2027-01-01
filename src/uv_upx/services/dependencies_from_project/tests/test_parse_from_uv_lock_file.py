from pathlib import Path
from typing import TYPE_CHECKING

from uv_upx.services.dependencies_from_project.parse_from_uv_lock import parse_from_uv_lock
from uv_upx.services.dependencies_from_project.parse_from_uv_lock_file import parse_from_uv_lock_file
from uv_upx.services.package_name import PackageName

if TYPE_CHECKING:
    import pytest


def test_parse_from_uv_lock_file() -> None:
    registry = parse_from_uv_lock_file(
        """
version = 1

[[package]]
name = "Typing_Extensions"
version = "4.15.0"

[[package]]
name = "pydantic"
version = "2.12.5"

[[package]]
name = "dynamic-version"
source = { editable = "." }
""",
    )

    assert registry.root == {
        PackageName("typing-extensions"): "4.15.0",
        PackageName("pydantic"): "2.12.5",
    }


def test_parse_from_uv_lock_uses_utf8(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lock = tmp_path / "uv.lock"
    _ = lock.write_text(
        'version = 1\n\n[[package]]\nname = "demo"\nversion = "1.0"\nsource = { editable = "café" }\n',
        encoding="utf-8",
    )
    read_text = Path.read_text

    def read_with_ascii_default(path: Path, *, encoding: str = "ascii") -> str:
        return read_text(path, encoding=encoding)

    monkeypatch.setattr(Path, "read_text", read_with_ascii_default)

    assert parse_from_uv_lock(tmp_path).root == {PackageName("demo"): "1.0"}
