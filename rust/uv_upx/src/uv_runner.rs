//! Run `uv lock` and `uv sync` as subprocesses (`uv` from `PATH`, in the project directory).

use std::io::Write;
use std::path::Path;
use std::process::{Command, ExitStatus, Stdio};
use std::sync::OnceLock;
use std::sync::atomic::{AtomicBool, Ordering};

use crate::error::{Error, Result};
use crate::report::RunReport;

static INTERRUPTED: AtomicBool = AtomicBool::new(false);

/// The terminal signals uv too. Let it finish before the updater restores any files.
pub(crate) fn install_interrupt_handler() -> Result<()> {
    static HANDLER: OnceLock<std::result::Result<(), String>> = OnceLock::new();
    HANDLER
        .get_or_init(|| {
            ctrlc::set_handler(|| INTERRUPTED.store(true, Ordering::Relaxed)).map_err(|error| error.to_string())
        })
        .clone()
        .map_err(Error::InterruptHandler)
}

pub(crate) fn clear_interrupt() {
    INTERRUPTED.store(false, Ordering::Relaxed);
}

pub(crate) fn check_interrupt() -> Result<()> {
    if INTERRUPTED.load(Ordering::Relaxed) {
        return Err(Error::Interrupted);
    }
    Ok(())
}

/// Whether a finished `uv` counts as interrupted. `flag` is what the Ctrl-C handler has set so far.
///
/// The rollback ignores the flag: the handler thread of the Ctrl-C that started the rollback may run only after it
/// was cleared, and must not fail a rollback whose `uv` was not itself interrupted.
fn check_child(status: ExitStatus, flag: bool, is_rollback: bool) -> Result<()> {
    // The child can exit before ctrlc's handler thread gets scheduled.
    #[cfg(unix)]
    {
        use std::os::unix::process::ExitStatusExt;

        if status.signal() == Some(nix::libc::SIGINT) {
            return Err(Error::Interrupted);
        }
    }
    #[cfg(not(unix))]
    let _ = status;
    if flag && !is_rollback {
        return Err(Error::Interrupted);
    }
    Ok(())
}

/// The text uv prints when a `>=` constraint meets a version with a local segment.
pub const ERROR_TEXT_PART_NON_EMPTY_LOCAL_SEGMENT: &str =
    "Operator >= is incompatible with versions containing non-empty local segments";

/// The arguments of `uv lock`.
#[must_use]
pub fn lock_args(upgrade: bool) -> Vec<&'static str> {
    let mut args = vec!["lock"];
    if upgrade {
        args.push("--upgrade");
    }
    args
}

/// The error of a failed `uv lock`, from what it printed.
#[must_use]
pub fn classify_lock_failure(stderr: &str) -> Error {
    if stderr.contains(ERROR_TEXT_PART_NON_EMPTY_LOCAL_SEGMENT) {
        Error::NonEmptyLocalSegments
    } else {
        Error::UnresolvedLock
    }
}

/// `uv lock`, with `--upgrade` when asked. uv's stderr is shown to the user after the run (it is captured to detect
/// the local-segment error); its stdout passes through (to stderr with `--json`). The call is recorded in `report`.
///
/// # Errors
///
/// `Error::NonEmptyLocalSegments` or `Error::UnresolvedLock` on a non-zero exit, `Error::UvNotRunnable` when `uv`
/// cannot be started, or `Error::Interrupted` on Ctrl-C.
pub fn run_uv_lock(workdir: &Path, upgrade: bool, report: &mut RunReport) -> Result<()> {
    let args = lock_args(upgrade);
    let output = Command::new("uv")
        .args(&args)
        .current_dir(workdir)
        .stdin(Stdio::inherit())
        .stdout(report.uv_stdout())
        .stderr(Stdio::piped())
        .output()
        .map_err(Error::UvNotRunnable)?;
    report.add_uv_step(&args, output.status.success());

    // Best effort, like `sys.stderr.write`: a closed stderr is not an error of the upgrade.
    let _ = std::io::stderr().write_all(&output.stderr);

    check_child(output.status, INTERRUPTED.load(Ordering::Relaxed), false)?;
    if output.status.success() {
        return Ok(());
    }
    Err(classify_lock_failure(&String::from_utf8_lossy(&output.stderr)))
}

/// How `uv sync` runs.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum UvSyncMode {
    /// `--upgrade`
    Upgrade,
    /// `--frozen`: install exactly the lock file (the rollback).
    Frozen,
    /// No extra flag.
    Default,
}

/// The arguments of `uv sync`: `--all-groups --all-extras --all-packages` when `include_all`, then the mode's flag.
#[must_use]
pub fn sync_args(uv_sync_mode: UvSyncMode, include_all: bool) -> Vec<&'static str> {
    let mut args = vec!["sync"];
    if include_all {
        args.extend(["--all-groups", "--all-extras", "--all-packages"]);
    }
    match uv_sync_mode {
        UvSyncMode::Upgrade => args.push("--upgrade"),
        UvSyncMode::Frozen => args.push("--frozen"),
        UvSyncMode::Default => {}
    }
    args
}

/// `uv sync` (see [`sync_args`]).
///
/// # Errors
///
/// `Error::UnresolvedSync` on a non-zero exit, `Error::UvNotRunnable` when `uv` cannot be started, or
/// `Error::Interrupted` on Ctrl-C.
pub fn run_uv_sync(workdir: &Path, uv_sync_mode: UvSyncMode, include_all: bool, report: &mut RunReport) -> Result<()> {
    let args = sync_args(uv_sync_mode, include_all);
    let status = Command::new("uv")
        .args(&args)
        .current_dir(workdir)
        .stdout(report.uv_stdout())
        .status()
        .map_err(Error::UvNotRunnable)?;
    report.add_uv_step(&args, status.success());
    // `--frozen` is only used by the rollback.
    let is_rollback = uv_sync_mode == UvSyncMode::Frozen;
    check_child(status, INTERRUPTED.load(Ordering::Relaxed), is_rollback)?;
    if status.success() {
        Ok(())
    } else {
        Err(Error::UnresolvedSync)
    }
}

#[cfg(test)]
mod tests {
    use super::{
        ERROR_TEXT_PART_NON_EMPTY_LOCAL_SEGMENT, UvSyncMode, check_child, classify_lock_failure, lock_args, sync_args,
    };
    use crate::error::Error;

    #[test]
    fn late_interrupt_flag_does_not_fail_the_rollback() {
        let success = std::process::ExitStatus::default();

        assert!(matches!(check_child(success, true, false), Err(Error::Interrupted)));
        assert!(check_child(success, true, true).is_ok());
        assert!(check_child(success, false, false).is_ok());
    }

    #[test]
    fn lock_args_cases() {
        assert_eq!(lock_args(false), vec!["lock"]);
        assert_eq!(lock_args(true), vec!["lock", "--upgrade"]);
    }

    #[test]
    fn lock_failure_classification() {
        assert!(matches!(
            classify_lock_failure(&format!("error: {ERROR_TEXT_PART_NON_EMPTY_LOCAL_SEGMENT}\n")),
            Error::NonEmptyLocalSegments
        ));
        assert!(matches!(
            classify_lock_failure("error: No solution found\n"),
            Error::UnresolvedLock
        ));
    }

    #[test]
    fn sync_args_cases() {
        assert_eq!(
            sync_args(UvSyncMode::Default, true),
            vec!["sync", "--all-groups", "--all-extras", "--all-packages"]
        );
        assert_eq!(
            sync_args(UvSyncMode::Frozen, true),
            vec!["sync", "--all-groups", "--all-extras", "--all-packages", "--frozen"]
        );
        assert_eq!(sync_args(UvSyncMode::Upgrade, false), vec!["sync", "--upgrade"]);
    }
}
