//! `upgrade run --json` against the golden files of the Python tests (`src/uv_upx/tests/test_json_result.py`).

mod common;

use common::{FakeUv, MEMBER_PYPROJECT, ROOT_PYPROJECT, WORKSPACE_LOCK, run, stdout, uv_upx, workspace, write};

const UPDATED: &str = include_str!("../../../src/uv_upx/tests/golden/upgrade_run.json");
const FAILED: &str = include_str!("../../../src/uv_upx/tests/golden/upgrade_run_failed.json");

#[test]
fn json_result_golden() {
    let updated = FakeUv::new(WORKSPACE_LOCK);
    let failed = FakeUv::new(WORKSPACE_LOCK).sync_fails();
    for (fake, expected, code) in [(updated, UPDATED, 0), (failed, FAILED, 1)] {
        let (dir, _member) = workspace();
        let mut command = uv_upx();
        command.args(["upgrade", "run", "--json", "--project"]).arg(dir.path());
        let output = run(fake.apply(&mut command));
        assert_eq!(output.status.code(), Some(code));
        assert_eq!(stdout(&output), expected);
    }
}

/// The pinned profile rewrites `==` on disk before `uv lock`: a later file that cannot be written must not leave
/// the earlier one changed.
#[test]
fn a_failed_pinned_rewrite_restores_the_files_and_says_so() {
    let fake = FakeUv::new(WORKSPACE_LOCK);
    let (dir, member) = workspace();
    let root = ROOT_PYPROJECT.replace("httpx>=0.24.0", "httpx==0.24.0");
    write(&dir.path().join("pyproject.toml"), &root);
    let member = member.join("pyproject.toml");
    let mut permissions = std::fs::metadata(&member).unwrap().permissions();
    permissions.set_readonly(true);
    std::fs::set_permissions(&member, permissions).unwrap();

    let mut command = uv_upx();
    command
        .args([
            "upgrade",
            "run",
            "--json",
            "--no-sync",
            "--profile",
            "with_pinned",
            "--project",
        ])
        .arg(dir.path());
    let output = run(fake.apply(&mut command));

    assert_eq!(output.status.code(), Some(1));
    assert_eq!(
        std::fs::read_to_string(dir.path().join("pyproject.toml")).unwrap(),
        root
    );
    assert_eq!(std::fs::read_to_string(&member).unwrap(), MEMBER_PYPROJECT);
    let report: serde_json::Value = serde_json::from_str(&stdout(&output)).unwrap();
    assert_eq!(report["status"], "failed");
    assert_eq!(report["rolled_back"], true);
    assert!(report["error"].as_str().unwrap().contains("read-only"), "{report}");
}

#[test]
fn a_failed_rollback_is_reported_and_not_rolled_back() {
    let fake = FakeUv::new(WORKSPACE_LOCK).sync_fails().frozen_sync_fails();
    let (dir, _member) = workspace();
    let mut command = uv_upx();
    command.args(["upgrade", "run", "--json", "--project"]).arg(dir.path());
    let output = run(fake.apply(&mut command));

    assert_eq!(output.status.code(), Some(1));
    let report: serde_json::Value = serde_json::from_str(&stdout(&output)).unwrap();
    assert_eq!(report["status"], "failed");
    assert_eq!(report["rolled_back"], false);
    let log = String::from_utf8_lossy(&output.stderr);
    assert!(log.contains("Failed to rollback:"), "{log}");
}

#[test]
fn json_refuses_interactive() {
    let output = run(uv_upx().args(["upgrade", "run", "--json", "--interactive"]));
    assert_eq!(output.status.code(), Some(2));
    assert_eq!(stdout(&output), "");
}
