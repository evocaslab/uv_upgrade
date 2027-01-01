from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from uv_upx.cli.main import app
from uv_upx.services.local_segments.constants import ERROR_TEXT_PART_I_NON_EMPTY_LOCAL_SEGMENT
from uv_upx.services.updater import UpdaterOptions, run_updater
from uv_upx.services.updater import rollback_updater as rollback_updater_module
from uv_upx.services.upgrade_profile import UpgradeProfile
from uv_upx.tests.fake_uv import FakeUv

if TYPE_CHECKING:
    import pathlib

PYPROJECT = """[project]
name = "demo"
version = "0.1.0"
dependencies = [
    # HTTP client
    "httpx>=0.24.0",
]
"""

LOCK_BEFORE = """version = 1

[[package]]
name = "httpx"
version = "0.24.0"
"""

LOCK_AFTER = LOCK_BEFORE.replace('"0.24.0"', '"0.28.1"')

UPGRADE = ["uv", "lock", "--upgrade"]
SYNC = ["uv", "sync", "--all-groups", "--all-extras", "--all-packages"]
SYNC_FROZEN = [*SYNC, "--frozen"]


def _project(root: pathlib.Path, lock: str = LOCK_BEFORE) -> tuple[pathlib.Path, pathlib.Path]:
    pyproject = root / "pyproject.toml"
    uv_lock = root / "uv.lock"
    _ = pyproject.write_text(PYPROJECT)
    _ = uv_lock.write_text(lock)
    return pyproject, uv_lock


def test_upgrade_writes_pyproject_and_syncs(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pyproject, uv_lock = _project(tmp_path)
    fake = FakeUv(lock_after_upgrade=LOCK_AFTER).install(monkeypatch)

    _ = run_updater(project_root_path=tmp_path, options=UpdaterOptions())

    assert pyproject.read_text() == PYPROJECT.replace(">=0.24.0", ">=0.28.1")
    assert uv_lock.read_text() == LOCK_AFTER
    assert fake.commands == [UPGRADE, SYNC]


def test_upgrade_keeps_version_epoch(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pyproject = tmp_path / "pyproject.toml"
    uv_lock = tmp_path / "uv.lock"
    before = """[project]
name = "demo"
version = "0.1.0"
dependencies = [
    "foo>=1!2.0,!=1!3.0",
    "bar!=2.0",
    "baz>=1,!=1.5",
]
"""
    lock_before = """version = 1

[[package]]
name = "foo"
version = "1!2.0"

[[package]]
name = "bar"
version = "2.1"

[[package]]
name = "baz"
version = "1.2"
"""
    lock_after = """version = 1

[[package]]
name = "foo"
version = "1!2.5"

[[package]]
name = "bar"
version = "2.2"

[[package]]
name = "baz"
version = "1.8"
"""
    _ = pyproject.write_text(before)
    _ = uv_lock.write_text(lock_before)
    _ = FakeUv(lock_after_upgrade=lock_after).install(monkeypatch)

    success = run_updater(project_root_path=tmp_path, options=UpdaterOptions(no_sync=True))

    assert success
    assert pyproject.read_text() == before.replace("foo>=1!2.0", "foo>=1!2.5").replace("baz>=1,", "baz>=1.8,")


def test_pinned_retry_keeps_local_pin(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    local_package = '\n[[package]]\nname = "foo"\nversion = "1.0.0+cpu"\n'
    pyproject, _ = _project(tmp_path, LOCK_BEFORE + local_package)
    before = PYPROJECT.replace('"httpx>=0.24.0"', '"foo==1.0.0+cpu", "httpx==0.24.0"')
    _ = pyproject.write_text(before)
    fake = FakeUv(
        lock_after_upgrade=LOCK_AFTER + local_package,
        lock_returncode=1,
        lock_stderr=f"error: {ERROR_TEXT_PART_I_NON_EMPTY_LOCAL_SEGMENT}\n",
        lock_fails_on="foo>=1.0.0+cpu",
    ).install(monkeypatch)

    success = run_updater(project_root_path=tmp_path, options=UpdaterOptions(profile=UpgradeProfile.WITH_PINNED))

    assert success
    assert fake.commands == [UPGRADE, SYNC_FROZEN, UPGRADE, SYNC]
    assert pyproject.read_text() == before.replace("httpx==0.24.0", "httpx==0.28.1")


def test_no_sync_relocks_without_sync(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pyproject, _ = _project(tmp_path)
    fake = FakeUv(lock_after_upgrade=LOCK_AFTER).install(monkeypatch)

    _ = run_updater(project_root_path=tmp_path, options=UpdaterOptions(no_sync=True))

    assert ">=0.28.1" in pyproject.read_text()
    assert fake.commands == [UPGRADE, ["uv", "lock"]]


def test_dry_run_restores_files(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pyproject, uv_lock = _project(tmp_path)
    fake = FakeUv(lock_after_upgrade=LOCK_AFTER).install(monkeypatch)

    _ = run_updater(project_root_path=tmp_path, options=UpdaterOptions(dry_run=True))

    assert pyproject.read_text() == PYPROJECT
    assert uv_lock.read_text() == LOCK_BEFORE
    # No `uv sync`: a dry run neither creates nor changes the environment.
    assert fake.commands == [UPGRADE]


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize(("dry_run", "sync_fails"), [(True, False), (False, True)])
def test_restored_files_keep_their_line_ends(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, *, newline: str, dry_run: bool, sync_fails: bool
) -> None:
    pyproject, uv_lock = tmp_path / "pyproject.toml", tmp_path / "uv.lock"
    _ = pyproject.write_text(PYPROJECT, newline=newline)
    _ = uv_lock.write_text(LOCK_BEFORE, newline=newline)
    before = pyproject.read_bytes(), uv_lock.read_bytes()
    _ = FakeUv(lock_after_upgrade=LOCK_AFTER, sync_fails=sync_fails).install(monkeypatch)

    _ = run_updater(project_root_path=tmp_path, options=UpdaterOptions(dry_run=dry_run))

    assert (pyproject.read_bytes(), uv_lock.read_bytes()) == before


def test_nothing_to_upgrade_restores_lock(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lock_up_to_date = LOCK_BEFORE + "\n# re-resolved\n"
    pyproject, uv_lock = _project(tmp_path)
    fake = FakeUv(lock_after_upgrade=lock_up_to_date).install(monkeypatch)

    _ = run_updater(project_root_path=tmp_path, options=UpdaterOptions(no_sync=True))

    assert pyproject.read_text() == PYPROJECT
    assert uv_lock.read_text() == LOCK_BEFORE
    assert fake.commands == [UPGRADE]


def test_failed_dry_run_rollback_returns_false(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _ = _project(tmp_path)
    _ = FakeUv(lock_after_upgrade=LOCK_AFTER).install(monkeypatch)

    def _fail_save(_path: pathlib.Path, _data: object) -> None:
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr(rollback_updater_module, "toml_save", _fail_save)

    success = run_updater(project_root_path=tmp_path, options=UpdaterOptions(dry_run=True))

    assert not success
    assert "Failed to rollback:" in caplog.text


def test_failed_sync_rolls_back(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pyproject, uv_lock = _project(tmp_path)
    fake = FakeUv(lock_after_upgrade=LOCK_AFTER, sync_fails=True).install(monkeypatch)

    _ = run_updater(project_root_path=tmp_path, options=UpdaterOptions())

    assert pyproject.read_text() == PYPROJECT
    assert uv_lock.read_text() == LOCK_BEFORE
    assert fake.commands == [UPGRADE, SYNC, SYNC_FROZEN]


def test_failed_lock_rolls_back(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pyproject, uv_lock = _project(tmp_path)
    _ = FakeUv(lock_after_upgrade=LOCK_AFTER, lock_returncode=1, lock_stderr="error: No solution found\n").install(
        monkeypatch,
    )

    _ = run_updater(project_root_path=tmp_path, options=UpdaterOptions(no_sync=True))

    assert pyproject.read_text() == PYPROJECT
    assert uv_lock.read_text() == LOCK_BEFORE


def test_failed_final_lock_rolls_back(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pyproject, uv_lock = _project(tmp_path)
    fake = FakeUv(lock_after_upgrade=LOCK_AFTER, relock_fails=True).install(monkeypatch)

    success = run_updater(project_root_path=tmp_path, options=UpdaterOptions(no_sync=True))

    assert not success
    assert pyproject.read_text() == PYPROJECT
    assert uv_lock.read_text() == LOCK_BEFORE
    assert fake.commands[:2] == [UPGRADE, ["uv", "lock"]]


@pytest.mark.parametrize(("stop_at", "dry_run"), [(UPGRADE, False), (UPGRADE, True), (SYNC, False)])
def test_ctrl_c_restores_the_files(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    stop_at: list[str],
    *,
    dry_run: bool,
) -> None:
    pyproject, uv_lock = _project(tmp_path)
    _ = pyproject.write_text(PYPROJECT.replace(">=0.24.0", "==0.24.0"))
    _ = FakeUv(lock_after_upgrade=LOCK_AFTER, interrupt_at=stop_at).install(monkeypatch)

    with pytest.raises(KeyboardInterrupt):
        _ = run_updater(
            project_root_path=tmp_path,
            options=UpdaterOptions(dry_run=dry_run, profile=UpgradeProfile.WITH_PINNED),
        )

    assert pyproject.read_text() == PYPROJECT.replace(">=0.24.0", "==0.24.0")
    assert uv_lock.read_text() == LOCK_BEFORE


def test_package_locked_at_two_versions_is_left_alone(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    forked = """    "numpy>=1.26; python_version < '3.11'",
    "numpy>=2.0; python_version >= '3.11'",
"""
    pyproject, _ = _project(tmp_path)
    before = PYPROJECT.replace("    # HTTP client\n", forked + "    # HTTP client\n")
    _ = pyproject.write_text(before)
    numpy_lock = "".join(f'\n[[package]]\nname = "numpy"\nversion = "{version}"\n' for version in ("1.26.4", "2.3.5"))
    _ = FakeUv(lock_after_upgrade=LOCK_AFTER + numpy_lock).install(monkeypatch)

    _ = run_updater(project_root_path=tmp_path, options=UpdaterOptions())

    assert pyproject.read_text() == before.replace("httpx>=0.24.0", "httpx>=0.28.1")
    assert "numpy is locked at several versions (1.26.4, 2.3.5)" in caplog.text


def test_cli_keep_unconstrained(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pyproject = tmp_path / "pyproject.toml"
    _ = pyproject.write_text(PYPROJECT.replace('"httpx>=0.24.0"', '"httpx"'))
    _ = (tmp_path / "uv.lock").write_text(LOCK_BEFORE)
    _ = FakeUv(lock_after_upgrade=LOCK_AFTER).install(monkeypatch)

    result = CliRunner().invoke(app, ["upgrade", "run", "--project", str(tmp_path), "--keep-unconstrained"])

    assert result.exit_code == 0, result.output
    assert pyproject.read_text() == PYPROJECT.replace('"httpx>=0.24.0"', '"httpx"')


def test_cli_dry_run(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pyproject, _ = _project(tmp_path)
    fake = FakeUv(lock_after_upgrade=LOCK_AFTER).install(monkeypatch)

    result = CliRunner().invoke(app, ["upgrade", "run", "--project", str(tmp_path), "--dry-run"])

    assert result.exit_code == 0, result.output
    assert pyproject.read_text() == PYPROJECT
    assert fake.commands == [UPGRADE]
