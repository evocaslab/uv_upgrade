import enum
import subprocess
from typing import TYPE_CHECKING

from uv_upx.services.run_uv_related.exceptions import UnresolvedDependencyError

if TYPE_CHECKING:
    import pathlib

    from uv_upx.services.run_report import RunReport


class UvSyncMode(enum.Enum):
    UPGRADE = enum.auto()
    FROZEN = enum.auto()
    DEFAULT = enum.auto()


def run_uv_sync(
    workdir: pathlib.Path,
    uv_sync_mode: UvSyncMode,
    *,
    include_all: bool = True,
    report: RunReport | None = None,
) -> None:
    # uv sync --all-groups --all-extras --all-packages --frozen
    command = ["uv", "sync"]
    if include_all:
        command.extend(["--all-groups", "--all-extras", "--all-packages"])

    match uv_sync_mode:
        case UvSyncMode.UPGRADE:
            command.append("--upgrade")
        case UvSyncMode.FROZEN:
            command.append("--frozen")
        case UvSyncMode.DEFAULT:
            pass

    try:
        _ = subprocess.run(  # noqa: S603  # Fixed argv: `uv` and flags built here, no user input.
            command,
            check=True,
            cwd=workdir,
            stdout=report.uv_stdout if report else None,
        )
    except subprocess.CalledProcessError as e:
        if report:
            report.add_uv_step(command, ok=False)
        msg = "Failed to sync dependencies with 'uv sync'. Please check your dependency specifications."
        raise UnresolvedDependencyError(
            msg,
        ) from e
    if report:
        report.add_uv_step(command, ok=True)
