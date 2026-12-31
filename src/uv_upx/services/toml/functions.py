from typing import TYPE_CHECKING

import tomlkit
from tomlkit import TOMLDocument

from uv_upx.services.toml.replace_file import replace_file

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
    """Write the file; a failed or interrupted write leaves the old content."""
    replace_file(path, toml_dumps(data).encode("utf-8"))
