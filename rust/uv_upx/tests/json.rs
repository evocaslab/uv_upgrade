//! `upgrade run --json` against the golden files of the Python tests (`src/uv_upx/tests/test_json_result.py`).

mod common;

use common::{FakeUv, WORKSPACE_LOCK, run, stdout, uv_upx, workspace};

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

#[test]
fn json_refuses_interactive() {
    let output = run(uv_upx().args(["upgrade", "run", "--json", "--interactive"]));
    assert_eq!(output.status.code(), Some(2));
    assert_eq!(stdout(&output), "");
}
