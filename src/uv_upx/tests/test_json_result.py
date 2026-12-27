"""`upgrade run --json` (US-4). The golden files are shared with the Rust tests (`rust/uv_upx/tests/json.rs`)."""

import json
import pathlib

import pytest
from typer.testing import CliRunner

from uv_upx.cli.main import app
from uv_upx.tests.fake_uv import FakeUv
from uv_upx.tests.test_updater import LOCK_FILE_CONTENTS, MEMBER_PYPROJECT, ROOT_PYPROJECT

GOLDEN = pathlib.Path(__file__).parent / "golden"


def _write_workspace(root: pathlib.Path) -> None:
    _ = (root / "pyproject.toml").write_text(ROOT_PYPROJECT)
    _ = (root / "uv.lock").write_text("version = 1\n")
    member = root / "packages" / "context"
    member.mkdir(parents=True)
    _ = (member / "pyproject.toml").write_text(MEMBER_PYPROJECT)


@pytest.mark.parametrize(
    ("golden", "flags", "sync_fails"),
    [
        ("upgrade_run.json", [], False),
        ("upgrade_run_failed.json", [], True),
    ],
)
def test_json_result_golden(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    golden: str,
    flags: list[str],
    *,
    sync_fails: bool,
) -> None:
    _write_workspace(tmp_path)
    _ = FakeUv(lock_after_upgrade=LOCK_FILE_CONTENTS, sync_fails=sync_fails).install(monkeypatch)

    result = CliRunner().invoke(app, ["upgrade", "run", "--json", "--project", str(tmp_path), *flags])

    assert result.exit_code == int(sync_fails)
    assert result.stdout == (GOLDEN / golden).read_text()


@pytest.mark.parametrize(
    ("flags", "status"),
    [(["--dry-run"], "dry_run"), (["--keep-unconstrained", "--no-sync"], "updated")],
)
def test_json_result_status(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    flags: list[str],
    status: str,
) -> None:
    _write_workspace(tmp_path)
    _ = FakeUv(lock_after_upgrade=LOCK_FILE_CONTENTS).install(monkeypatch)

    result = CliRunner().invoke(app, ["upgrade", "run", "--json", "--project", str(tmp_path), *flags])

    assert f'\n  "status": "{status}",\n' in result.stdout
    assert json.loads(result.stdout)


def test_json_refuses_interactive(tmp_path: pathlib.Path) -> None:
    result = CliRunner().invoke(app, ["upgrade", "run", "--json", "--interactive", "--project", str(tmp_path)])

    assert result.exit_code == 2  # noqa: PLR2004  # The exit code of a usage error.
    assert not result.stdout
