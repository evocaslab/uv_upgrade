import enum
import pathlib
import sys
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from uv_upx.services.dependency_up.models.changes_list import ChangesList
    from uv_upx.services.dependency_up.models.dependency_parsed import DependencyParsed

SCHEMA_VERSION = 1
"""Raised when a field is removed or changes its meaning; a new field keeps it."""


class RunStatus(enum.StrEnum):
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    DRY_RUN = "dry_run"
    FAILED = "failed"


class ChangeRecord(BaseModel):
    file: str
    """The `pyproject.toml`, relative to the project root, with `/`."""
    package: str
    old: str
    """The version constraints before, like `>=1.0,<2`; empty when there were none."""
    new: str


class UvStep(BaseModel):
    command: str
    ok: bool


def _constraints(dependency: DependencyParsed) -> str:
    return ",".join(str(constraint) for constraint in dependency.version_constraints)


class RunReport(BaseModel):
    """Filled while the upgrade runs. The excluded fields steer the run and are not printed."""

    schema_version: int = SCHEMA_VERSION
    status: RunStatus = RunStatus.UNCHANGED
    changes: list[ChangeRecord] = Field(default_factory=list[ChangeRecord])
    """What the run wrote to the files. With `rolled_back`, none of it is left on disk."""
    uv_steps: list[UvStep] = Field(default_factory=list[UvStep])
    rolled_back: bool = False
    error: str | None = None

    project_root_path: pathlib.Path = Field(exclude=True)
    json_output: bool = Field(default=False, exclude=True)

    @property
    def uv_stdout(self) -> int | None:
        """Where `uv` writes its stdout: with `--json`, stderr, so that stdout holds the result alone."""
        return sys.__stderr__.fileno() if self.json_output and sys.__stderr__ else None

    def _relative_name(self, path: pathlib.Path) -> str:
        if path.is_relative_to(self.project_root_path):
            path = path.relative_to(self.project_root_path)
        return path.as_posix()

    def add_changes(self, changes: ChangesList) -> None:
        self.changes.extend(
            ChangeRecord(
                file=self._relative_name(change.py_project_path),
                package=change.from_item.get_name(),
                old=_constraints(change.from_item),
                new=_constraints(change.to_item),
            )
            for change in changes
            if change.py_project_path is not None
        )

    def add_uv_step(self, command: list[str], *, ok: bool) -> None:
        self.uv_steps.append(UvStep(command=" ".join(command), ok=ok))
