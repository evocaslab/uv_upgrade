import contextlib
import stat
from typing import TYPE_CHECKING

import tomlkit
from tomlkit import TOMLDocument

if TYPE_CHECKING:
    from pathlib import Path

# TODO: (?) Use also "https://github.com/galactixx/tomlkit-extras"


def toml_parse(content: str) -> TOMLDocument:
    return tomlkit.parse(content)


def toml_load(path: Path) -> TOMLDocument:
    # Bytes, not text: the line ends of the file stay as they are, also after a rollback.
    return toml_parse(path.read_bytes().decode("utf-8"))


def toml_dumps(data: TOMLDocument) -> str:
    return data.as_string()


def toml_save(path: Path, data: TOMLDocument) -> None:
    """Replace the file in one step: a failed or interrupted write leaves the old file."""
    # A link stays a link: the file it names is replaced.
    target = path.resolve()
    temporary = target.with_name(f"{target.name}.uv-upx-tmp")
    try:
        _ = temporary.write_bytes(toml_dumps(data).encode("utf-8"))
        with contextlib.suppress(FileNotFoundError):
            temporary.chmod(stat.S_IMODE(target.stat().st_mode))
        _ = temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
