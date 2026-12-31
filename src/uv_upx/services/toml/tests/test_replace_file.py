import errno
import os
import stat
import sys
from pathlib import Path
from typing import IO

import pytest

from uv_upx.services.toml import toml_load, toml_save
from uv_upx.services.toml.replace_file import replace_file

OLD = b"a = 1\n"
NEW = b"a = 22\n"
SHARED = 0o660
FOLDER_READ_ONLY = 0o555
FOLDER_WRITABLE = 0o755

unix_only = pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such owner and mode")


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = tmp_path / "pyproject.toml"
    _ = path.write_bytes(OLD)
    return path


def _refuse_rename(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    def replace(_self: Path, _target: Path) -> Path:
        raise OSError(code, os.strerror(code))

    monkeypatch.setattr(Path, "replace", replace)


def test_the_line_ends_stay_after_an_edit(path: Path) -> None:
    _ = path.write_bytes(b"# x\r\na = 1\r\n")
    data = toml_load(path)
    data["a"] = 2

    toml_save(path, data)

    assert path.read_bytes() == b"# x\r\na = 2\r\n"


@pytest.mark.parametrize("code", [errno.EIO, errno.ENOSPC])
def test_a_failed_write_leaves_the_old_file(path: Path, monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    _refuse_rename(monkeypatch, code)

    with pytest.raises(OSError, match=os.strerror(code)):
        replace_file(path, NEW)

    assert path.read_bytes() == OLD
    assert list(path.parent.iterdir()) == [path]


@unix_only
def test_the_mode_stays(path: Path) -> None:
    path.chmod(SHARED)

    replace_file(path, NEW)

    assert path.read_bytes() == NEW
    assert stat.S_IMODE(path.stat().st_mode) == SHARED


@unix_only
@pytest.mark.parametrize("refused", [False, True])
def test_the_owner_stays(path: Path, monkeypatch: pytest.MonkeyPatch, *, refused: bool) -> None:
    before = path.stat()
    asked: list[tuple[int, int]] = []

    def fstat(fd: int) -> os.stat_result:
        # The new file belongs to somebody else, as when root edits a file of a user.
        values = list(os.stat(fd))
        values[stat.ST_UID] += 1
        return os.stat_result(values)

    def fchown(_fd: int, uid: int, gid: int) -> None:
        asked.append((uid, gid))
        if refused:
            raise PermissionError(errno.EPERM, os.strerror(errno.EPERM))

    monkeypatch.setattr(os, "fstat", fstat)
    monkeypatch.setattr(os, "fchown", fchown)

    replace_file(path, NEW)

    assert asked == [(before.st_uid, before.st_gid)]
    assert path.read_bytes() == NEW
    # An owner that cannot be given to a new file is kept by writing into the old one.
    assert (path.stat().st_ino == before.st_ino) == refused
    assert list(path.parent.iterdir()) == [path]


def test_a_single_mounted_file_is_written_in_place(
    path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    before = path.stat()
    _refuse_rename(monkeypatch, errno.EBUSY)

    replace_file(path, NEW)
    assert path.read_bytes() == NEW
    # Shorter than before: nothing of the longer content stays.
    replace_file(path, OLD)
    assert path.read_bytes() == OLD

    assert path.stat().st_ino == before.st_ino
    assert list(path.parent.iterdir()) == [path]
    assert f"{path} cannot be replaced in one step" in caplog.text
    assert "written in place" in caplog.text


@unix_only
def test_a_file_in_a_protected_folder_is_written_in_place(path: Path, caplog: pytest.LogCaptureFixture) -> None:
    path.parent.chmod(FOLDER_READ_ONLY)
    try:
        if os.access(path.parent, os.W_OK):
            pytest.skip("root may write everywhere")
        replace_file(path, NEW)
    finally:
        path.parent.chmod(FOLDER_WRITABLE)

    assert path.read_bytes() == NEW
    assert "written in place" in caplog.text


def test_a_failed_write_in_place_puts_the_old_content_back(path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _refuse_rename(monkeypatch, errno.EBUSY)
    real_open = Path.open
    failed: list[Path] = []

    def open_and_fail_once(self: Path, mode: str = "r", buffering: int = -1) -> IO[bytes]:
        if mode == "r+b" and not failed:
            failed.append(self)
            with real_open(self, "wb") as file:
                _ = file.write(NEW[:3])
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return real_open(self, mode, buffering)

    monkeypatch.setattr(Path, "open", open_and_fail_once)

    with pytest.raises(OSError, match=os.strerror(errno.ENOSPC)):
        replace_file(path, NEW)

    assert failed == [path.resolve()]
    assert path.read_bytes() == OLD


@unix_only
def test_a_leftover_link_is_not_followed(path: Path, tmp_path: Path) -> None:
    other = tmp_path / "other"
    _ = other.write_bytes(OLD)
    (tmp_path / "pyproject.toml.uv-upx-tmp").symlink_to(other)

    replace_file(path, NEW)

    assert path.read_bytes() == NEW
    assert other.read_bytes() == OLD
