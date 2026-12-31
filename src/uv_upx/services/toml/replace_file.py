"""Write a file so that a failure leaves the old content, and the owner and the mode stay."""

import errno
import logging
import os
import stat
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

RENAME_REFUSED = frozenset({errno.EACCES, errno.EBUSY, errno.EPERM, errno.EROFS, errno.EXDEV})
"""The system does not allow the step at all: a mount point, a protected folder, an owner we may not set."""

_WRITTEN_IN_PLACE = " ".join(
    (
        "%s cannot be replaced in one step (it may be mounted as a single file, or its folder or owner is protected),",
        "so it is written in place. Do not stop the run while it writes.",
    )
)


def replace_file(path: Path, content: bytes) -> None:
    """Replace the file in one step, or write it in place (with a warning) where a rename is refused."""
    # A link stays a link: the file it names is replaced.
    target = path.resolve()
    if not target.exists():
        _rename_over(target, content, old=None)
        return

    old_content = target.read_bytes()
    # Nothing to change is not a write, so a rollback passes over a file that was never touched.
    if old_content == content:
        return
    # The rename would replace a protected file all the same.
    if not os.access(target, os.W_OK):
        msg = f"{path} is read-only, so it is not changed. Make it writable (chmod u+w) and run again."
        raise PermissionError(msg)

    try:
        _rename_over(target, content, old=target.stat())
    except OSError as e:
        if e.errno not in RENAME_REFUSED:
            raise
        logging.getLogger(__name__).warning(_WRITTEN_IN_PLACE, path)
        _write_in_place(target, content, old_content=old_content)


def _rename_over(target: Path, content: bytes, *, old: os.stat_result | None) -> None:
    temporary = target.with_name(f"{target.name}.uv-upx-tmp")
    # Left by a killed run. The new one is created, never opened: nobody can put a link to another file there.
    temporary.unlink(missing_ok=True)
    try:
        with temporary.open("xb") as file:
            _ = file.write(content)
            if old is not None:
                new = os.fstat(file.fileno())
                if (new.st_uid, new.st_gid) != (old.st_uid, old.st_gid):
                    os.fchown(file.fileno(), old.st_uid, old.st_gid)
                # After the owner: a change of the owner can clear mode bits.
                os.fchmod(file.fileno(), stat.S_IMODE(old.st_mode))
        _ = temporary.replace(target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _write_in_place(target: Path, content: bytes, *, old_content: bytes) -> None:
    try:
        _overwrite(target, content)
    except BaseException:
        # Also on Ctrl-C: a half-written file is worse than the old one.
        _overwrite(target, old_content)
        raise


def _overwrite(target: Path, content: bytes) -> None:
    # Not emptied first: on a full disk the old blocks are still there for the old content.
    with target.open("r+b") as file:
        _ = file.write(content)
        _ = file.truncate()
