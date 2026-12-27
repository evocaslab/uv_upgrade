import contextlib
import os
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
    content = toml_dumps(data).encode("utf-8")
    if target.exists():
        # Nothing to change is not a write, so a rollback passes over a file that was never touched.
        if target.read_bytes() == content:
            return
        # The rename below would replace a protected file all the same.
        if not os.access(target, os.W_OK):
            msg = f"{path} is read-only, so it is not changed. Make it writable (chmod u+w) and run again."
            raise PermissionError(msg)
    temporary = target.with_name(f"{target.name}.uv-upx-tmp")
    try:
        _ = temporary.write_bytes(content)
        with contextlib.suppress(FileNotFoundError):
            temporary.chmod(stat.S_IMODE(target.stat().st_mode))
        _ = temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
