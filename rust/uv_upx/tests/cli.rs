//! The CLI and the upgrade flow through the binaries, with a fake `uv`: the counterparts of the Python tests
//! `test_run_updater.py`, `test_updater.py` and `test_version.py`.

mod common;

use common::{
    FakeUv, LOCK_BEFORE, MEMBER_PYPROJECT, PYPROJECT, ROOT_PYPROJECT, SYNC, SYNC_FROZEN, UPGRADE, WORKSPACE_LOCK,
    lock_after, log_lines, project, read, run, stderr, stdout, uv_upgrade, uv_upx, workspace,
};

fn upgrade_run(root: &std::path::Path, extra: &[&str]) -> std::process::Command {
    let mut command = uv_upx();
    command.args(["upgrade", "run", "--project"]).arg(root).args(extra);
    command
}

#[test]
fn version_of_both_binaries() {
    let expected = format!("uv-upx {}\n", env!("CARGO_PKG_VERSION"));
    for mut command in [uv_upx(), uv_upgrade()] {
        let output = run(command.arg("--version"));
        assert!(output.status.success());
        assert_eq!(stdout(&output), expected);
    }
    let output = run(uv_upx().args(["upgrade", "run", "--version"]));
    assert_eq!(stdout(&output), expected);
}

#[test]
fn version_matches_pyproject() {
    let pyproject = read(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../pyproject.toml"));
    let line = pyproject
        .lines()
        .find(|line| line.starts_with("version = "))
        .expect("pyproject.toml has a version");
    assert_eq!(line, format!("version = \"{}\"", env!("CARGO_PKG_VERSION")));
}

#[test]
fn missing_command_is_a_usage_error() {
    let output = run(&mut uv_upx());
    assert_eq!(output.status.code(), Some(2));
    assert!(stderr(&output).contains("Missing command."));
    let output = run(uv_upx().arg("upgrade"));
    assert_eq!(output.status.code(), Some(2));
    let output = run(uv_upgrade().arg("--bogus"));
    assert_eq!(output.status.code(), Some(2));
}

#[test]
fn project_must_be_a_directory() {
    let output = run(uv_upgrade().args(["--project", "/nonexistent/path"]));
    assert_eq!(output.status.code(), Some(1));
    assert!(stderr(&output).contains("Path /nonexistent/path is not a directory."));
}

#[test]
fn completion_refuses_an_unsupported_shell() {
    let home = tempfile::tempdir().unwrap();
    for flag in ["--show-completion", "--install-completion"] {
        let output = run(uv_upx().arg(flag).env("SHELL", "/bin/tcsh").env("HOME", home.path()));
        assert_eq!(output.status.code(), Some(1), "{flag}");
        assert!(
            stderr(&output).contains("is not supported for completion"),
            "{flag}: {}",
            stderr(&output)
        );
    }
    assert_eq!(std::fs::read_dir(home.path()).unwrap().count(), 0);
}

#[test]
fn missing_uv_lock_is_an_error() {
    let dir = tempfile::tempdir().unwrap();
    common::write(&dir.path().join("pyproject.toml"), PYPROJECT);
    let output = run(uv_upgrade().arg("--project").arg(dir.path()));
    assert_eq!(output.status.code(), Some(1));
    assert!(stderr(&output).contains("uv.lock does not exist."));
}

#[test]
fn invalid_pyproject_toml_names_the_file_and_preserves_both_files() {
    let invalid = "[project\n";
    let dir = project(invalid, LOCK_BEFORE);
    let pyproject = dir.path().join("pyproject.toml");
    let output = run(upgrade_run(dir.path(), &[]).env("PATH", ""));

    let logs = stderr(&output);
    assert_eq!(output.status.code(), Some(1), "{logs}");
    assert!(
        logs.contains(&format!("Invalid TOML in {}:", pyproject.display())),
        "{logs}"
    );
    assert_eq!(read(&pyproject), invalid);
    assert_eq!(read(&dir.path().join("uv.lock")), LOCK_BEFORE);
}

#[test]
fn missing_uv_rolls_back() {
    // The pinned profile rewrites `==` to `>=` before `uv lock`, so only the rollback restores the original bytes.
    let pinned = PYPROJECT.replace(">=", "==");
    let dir = project(&pinned, LOCK_BEFORE);
    let output = run(upgrade_run(dir.path(), &["--profile", "with_pinned"]).env("PATH", ""));
    let logs = stderr(&output);
    assert_eq!(output.status.code(), Some(1), "{logs}");
    assert_eq!(read(&dir.path().join("pyproject.toml")), pinned);
    assert_eq!(read(&dir.path().join("uv.lock")), LOCK_BEFORE);
    assert!(logs.contains("Failed to run 'uv':"), "{logs}");
    assert!(logs.contains("Failed to rollback: 'Failed to run 'uv':"), "{logs}");
}

#[cfg(unix)]
mod with_fake_uv {
    use std::fs::{self, Permissions};
    use std::os::unix::fs::PermissionsExt;
    use std::process::Stdio;

    use super::{
        FakeUv, LOCK_BEFORE, MEMBER_PYPROJECT, PYPROJECT, ROOT_PYPROJECT, SYNC, SYNC_FROZEN, UPGRADE, WORKSPACE_LOCK,
        lock_after, log_lines, project, read, run, stderr, upgrade_run, uv_upgrade, workspace,
    };

    #[test]
    fn upgrade_writes_pyproject_and_syncs() {
        let dir = project(PYPROJECT, LOCK_BEFORE);
        let fake = FakeUv::new(&lock_after());
        let output = run(fake.apply(uv_upgrade().arg("--project").arg(dir.path())));

        assert!(output.status.success(), "{}", stderr(&output));
        assert_eq!(
            read(&dir.path().join("pyproject.toml")),
            PYPROJECT.replace(">=0.24.0", ">=0.28.1")
        );
        assert_eq!(read(&dir.path().join("uv.lock")), lock_after());
        assert_eq!(fake.commands(), vec![UPGRADE, SYNC]);
        let logs = log_lines(&stderr(&output));
        assert!(
            logs.iter()
                .any(|line| line.ends_with("INFO -   httpx: >=0.24.0 -> >=0.28.1")),
            "{logs:?}"
        );
        assert_eq!(
            logs.last().unwrap(),
            "uv_upx.services.updater.finalize_updating - INFO - Synced dependencies successfully with updating uv.lock."
        );
    }

    #[test]
    fn no_sync_relocks_without_sync() {
        let dir = project(PYPROJECT, LOCK_BEFORE);
        let fake = FakeUv::new(&lock_after());
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--no-sync"])));

        assert!(output.status.success());
        assert!(read(&dir.path().join("pyproject.toml")).contains(">=0.28.1"));
        assert_eq!(fake.commands(), vec![UPGRADE, "uv lock"]);
    }

    #[test]
    fn dry_run_restores_files() {
        let dir = project(PYPROJECT, LOCK_BEFORE);
        let fake = FakeUv::new(&lock_after());
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--dry-run"])));

        assert!(output.status.success());
        assert_eq!(read(&dir.path().join("pyproject.toml")), PYPROJECT);
        assert_eq!(read(&dir.path().join("uv.lock")), LOCK_BEFORE);
        // No `uv sync`: a dry run neither creates nor changes the environment.
        assert_eq!(fake.commands(), vec![UPGRADE]);
        let logs = log_lines(&stderr(&output));
        assert_eq!(
            logs.last().unwrap(),
            "uv_upx.services.updater.run_updater - INFO - Dry run enabled, rolling back to previous state."
        );
    }

    #[test]
    fn nothing_to_upgrade_restores_lock() {
        let dir = project(PYPROJECT, LOCK_BEFORE);
        let fake = FakeUv::new(&format!("{LOCK_BEFORE}\n# re-resolved\n"));
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--no-sync"])));

        assert!(output.status.success());
        assert_eq!(read(&dir.path().join("pyproject.toml")), PYPROJECT);
        assert_eq!(read(&dir.path().join("uv.lock")), LOCK_BEFORE);
        assert_eq!(fake.commands(), vec![UPGRADE]);
    }

    #[test]
    fn interrupt_during_lock_restores_files() -> Result<(), Box<dyn std::error::Error>> {
        check_interrupt("lock", &[UPGRADE, SYNC_FROZEN])
    }

    #[test]
    fn interrupt_during_sync_restores_files() -> Result<(), Box<dyn std::error::Error>> {
        check_interrupt("sync", &[UPGRADE, SYNC, SYNC_FROZEN])
    }

    fn check_interrupt(step: &str, expected_commands: &[&str]) -> Result<(), Box<dyn std::error::Error>> {
        use std::os::unix::process::CommandExt;
        use std::process::Stdio;
        use std::time::{Duration, Instant};

        use nix::sys::signal::{Signal, killpg};
        use nix::unistd::Pid;

        // The pinned profile changes the project even before the first lock, and removes the lock before sync.
        let pinned = PYPROJECT.replace(">=", "==");
        let dir = project(&pinned, LOCK_BEFORE);
        let fake = FakeUv::new(&lock_after());
        let mut child = fake
            .apply(&mut upgrade_run(dir.path(), &["--profile", "with_pinned"]))
            .env("FAKE_UV_WAIT", step)
            .process_group(0)
            .stderr(Stdio::piped())
            .spawn()?;
        let group = Pid::from_raw(i32::try_from(child.id())?);
        let deadline = Instant::now() + Duration::from_secs(10);
        while !dir.path().join("uv-ready").exists() {
            assert!(child.try_wait()?.is_none(), "exited before uv {step}");
            if Instant::now() >= deadline {
                let _ = killpg(group, Signal::SIGKILL);
                let _ = child.wait();
                panic!("timed out waiting for uv {step}");
            }
            std::thread::sleep(Duration::from_millis(10));
        }
        killpg(group, Signal::SIGINT)?;
        let output = child.wait_with_output()?;
        let logs = stderr(&output);
        assert_eq!(output.status.code(), Some(1), "{logs}");
        assert_eq!(read(&dir.path().join("pyproject.toml")), pinned);
        assert_eq!(read(&dir.path().join("uv.lock")), LOCK_BEFORE);
        assert!(logs.contains("interrupted"), "{logs}");
        assert!(logs.contains("Rollback completed."), "{logs}");
        assert_eq!(fake.commands(), expected_commands);
        Ok(())
    }

    #[test]
    fn failed_sync_rolls_back() {
        let dir = project(PYPROJECT, LOCK_BEFORE);
        let fake = FakeUv::new(&lock_after()).sync_fails();
        let output = run(fake.apply(uv_upgrade().arg("--project").arg(dir.path())));

        // Like the Python version: the failure is logged and rolled back, and the exit code says so.
        assert_eq!(output.status.code(), Some(1));
        assert_eq!(read(&dir.path().join("pyproject.toml")), PYPROJECT);
        assert_eq!(read(&dir.path().join("uv.lock")), LOCK_BEFORE);
        assert_eq!(fake.commands(), vec![UPGRADE, SYNC, SYNC_FROZEN]);
        assert!(stderr(&output).contains("Failed to update dependencies: '<class 'uv_upx.services.run_uv_related.exceptions.UnresolvedDependencyError'>:Failed to sync dependencies with 'uv sync'. Please check your dependency specifications.' Rolling back to previous state."));
    }

    #[test]
    fn failed_lock_rolls_back() {
        let dir = project(PYPROJECT, LOCK_BEFORE);
        let fake = FakeUv::new(&lock_after()).lock_fails(1, "error: No solution found\n");
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--no-sync"])));

        assert_eq!(output.status.code(), Some(1));
        assert_eq!(read(&dir.path().join("pyproject.toml")), PYPROJECT);
        assert_eq!(read(&dir.path().join("uv.lock")), LOCK_BEFORE);
        // uv's stderr is shown to the user.
        assert!(stderr(&output).contains("error: No solution found\n"));
    }

    #[test]
    fn failed_interactive_prompt_rolls_back() {
        let pinned = PYPROJECT.replace(">=", "==");
        let dir = project(&pinned, LOCK_BEFORE);
        let fake = FakeUv::new(&lock_after());
        let mut command = upgrade_run(dir.path(), &["--interactive", "--profile", "with_pinned"]);
        let output = run(fake.apply(command.stdin(Stdio::null())));

        let logs = stderr(&output);
        assert_eq!(output.status.code(), Some(1), "{logs}");
        assert!(logs.contains("Interactive prompt failed:"), "{logs}");
        assert!(logs.contains("Rollback completed."), "{logs}");
        assert_eq!(read(&dir.path().join("pyproject.toml")), pinned);
        assert_eq!(read(&dir.path().join("uv.lock")), LOCK_BEFORE);
        assert_eq!(fake.commands(), [UPGRADE, SYNC_FROZEN]);
    }

    #[test]
    fn failed_lock_removal_rolls_back() -> std::io::Result<()> {
        let pinned = PYPROJECT.replace(">=", "==");
        let dir = project(&pinned, LOCK_BEFORE);
        let lock = dir.path().join("uv.lock");
        let probe = dir.path().join("unlink-probe");
        let fake = FakeUv::new(&lock_after());
        fs::write(&probe, "")?;
        let permissions = fs::metadata(dir.path())?.permissions();
        fs::set_permissions(dir.path(), Permissions::from_mode(0o555))?;
        let removal = fs::remove_file(&probe);
        let output = if removal.is_ok() {
            None
        } else {
            let mut command = upgrade_run(dir.path(), &["--profile", "with_pinned"]);
            Some(fake.apply(&mut command).output())
        };
        fs::set_permissions(dir.path(), permissions)?;
        let Some(output) = output else {
            return Ok(()); // A privileged process can remove files despite the directory mode.
        };
        assert_eq!(
            removal.map_err(|error| error.kind()),
            Err(std::io::ErrorKind::PermissionDenied)
        );

        let output = output?;
        let logs = stderr(&output);
        assert_eq!(output.status.code(), Some(1), "{logs}");
        assert!(
            logs.contains(&format!("Failed to remove {}:", lock.display())),
            "{logs}"
        );
        assert!(logs.contains("Rollback completed."), "{logs}");
        assert_eq!(read(&dir.path().join("pyproject.toml")), pinned);
        assert_eq!(read(&lock), LOCK_BEFORE);
        assert_eq!(fake.commands(), [UPGRADE, SYNC_FROZEN]);
        Ok(())
    }

    #[test]
    fn local_segments_fallback_pins_and_retries() {
        let pyproject = PYPROJECT.replace("httpx>=0.24.0", "httpx>=0.24.0+cpu");
        let dir = project(&pyproject, LOCK_BEFORE);
        let fake = FakeUv::new(&lock_after()).lock_fails_once(
            "error: Operator >= is incompatible with versions containing non-empty local segments (`+cpu`)\n",
        );
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--no-sync"])));

        assert!(output.status.success(), "{}", stderr(&output));
        // Rollback, pin with `==`, lock again, then the in-memory `>=` moves to the new version.
        assert_eq!(fake.commands(), vec![UPGRADE, UPGRADE, "uv lock"]);
        assert_eq!(
            read(&dir.path().join("pyproject.toml")),
            PYPROJECT.replace(">=0.24.0", ">=0.28.1")
        );
        assert!(
            stderr(&output).contains("Cannot proceed with pinned profile because there are local segments present.")
        );
    }

    #[test]
    fn cli_keep_unconstrained() {
        let pyproject = PYPROJECT.replace("\"httpx>=0.24.0\"", "\"httpx\"");
        let dir = project(&pyproject, LOCK_BEFORE);
        let fake = FakeUv::new(&lock_after());
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--keep-unconstrained"])));

        assert!(output.status.success(), "{}", stderr(&output));
        assert_eq!(read(&dir.path().join("pyproject.toml")), pyproject);
    }

    #[test]
    fn cli_dry_run() {
        let dir = project(PYPROJECT, LOCK_BEFORE);
        let fake = FakeUv::new(&lock_after());
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--dry-run"])));

        assert!(output.status.success(), "{}", stderr(&output));
        assert_eq!(read(&dir.path().join("pyproject.toml")), PYPROJECT);
        // No `uv sync`: a dry run neither creates nor changes the environment.
        assert_eq!(fake.commands(), vec![UPGRADE]);
    }

    #[test]
    fn verbose_lists_the_files() {
        let (dir, _) = workspace();
        let fake = FakeUv::new(WORKSPACE_LOCK);
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--verbose", "--no-sync"])));

        assert!(output.status.success(), "{}", stderr(&output));
        let logs = log_lines(&stderr(&output));
        assert_eq!(
            logs[0],
            "uv_upx.services.updater.run_updater - INFO - Found 2 pyproject.toml files in the workspace."
        );
        assert!(logs[1].ends_with("/pyproject.toml"));
        assert!(logs[2].ends_with("/packages/context/pyproject.toml"));
    }

    /// The sorted change lines that the updater logged.
    fn logged_changes(text: &str) -> Vec<String> {
        let mut changes: Vec<String> = log_lines(text)
            .into_iter()
            .filter_map(|line| {
                line.strip_prefix("uv_upx.services.dependency_up.handle_groups - INFO -   ")
                    .map(ToOwned::to_owned)
            })
            .collect();
        changes.sort();
        changes
    }

    #[test]
    fn upgrade_workspace() {
        let (dir, member) = workspace();
        let fake = FakeUv::new(WORKSPACE_LOCK);
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--no-sync"])));

        assert!(output.status.success(), "{}", stderr(&output));
        assert_eq!(
            logged_changes(&stderr(&output)),
            vec![
                "httpx:  -> >=0.28.1",
                "httpx: >=0.24.0 -> >=0.28.1",
                "pytest: >=8.0 -> >=9.0.1",
                "rich:  -> >=14.2.0",
            ]
        );
        // Workspace member "context" is untouched, comments and nested groups are kept.
        assert_eq!(
            read(&dir.path().join("pyproject.toml")),
            ROOT_PYPROJECT
                .replace("\"httpx>=0.24.0\"", "\"httpx>=0.28.1\"")
                .replace("[\"rich\"]", "[\"rich>=14.2.0\"]")
                .replace("\"pytest>=8.0\"", "\"pytest>=9.0.1\"")
        );
        // Pinned versions are kept with the default profile.
        assert_eq!(
            read(&member.join("pyproject.toml")),
            MEMBER_PYPROJECT.replace("\"httpx\"", "\"httpx>=0.28.1\"")
        );
    }

    #[test]
    fn upgrade_workspace_keep_unconstrained() {
        let (dir, member) = workspace();
        let fake = FakeUv::new(WORKSPACE_LOCK);
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--no-sync", "--keep-unconstrained"])));

        assert!(output.status.success(), "{}", stderr(&output));
        // "rich" and the member's "httpx" have no constraint: they are left alone.
        assert_eq!(
            logged_changes(&stderr(&output)),
            vec!["httpx: >=0.24.0 -> >=0.28.1", "pytest: >=8.0 -> >=9.0.1"]
        );
        assert_eq!(
            read(&dir.path().join("pyproject.toml")),
            ROOT_PYPROJECT
                .replace("\"httpx>=0.24.0\"", "\"httpx>=0.28.1\"")
                .replace("\"pytest>=8.0\"", "\"pytest>=9.0.1\"")
        );
        assert_eq!(read(&member.join("pyproject.toml")), MEMBER_PYPROJECT);
    }

    #[test]
    fn upgrade_workspace_with_pinned() {
        let (dir, member) = workspace();
        let fake = FakeUv::new(WORKSPACE_LOCK);
        let output = run(fake.apply(&mut upgrade_run(dir.path(), &["--no-sync", "--profile", "with_pinned"])));

        assert!(output.status.success(), "{}", stderr(&output));
        let member_text = read(&member.join("pyproject.toml"));
        assert!(member_text.contains("\"pydantic==2.12.5\""), "{member_text}");
        // The pinned profile deletes uv.lock before relocking, so `uv lock` runs without `--upgrade` at the end.
        assert_eq!(fake.commands(), vec![UPGRADE, "uv lock"]);
    }
}

mod help_snapshots {
    use super::{run, stdout, uv_upgrade, uv_upx};

    #[test]
    fn help_texts() {
        insta::assert_snapshot!("uv_upx_help", stdout(&run(uv_upx().arg("--help"))));
        insta::assert_snapshot!("uv_upgrade_help", stdout(&run(uv_upgrade().arg("--help"))));
        insta::assert_snapshot!(
            "upgrade_run_help",
            stdout(&run(uv_upx().args(["upgrade", "run", "--help"])))
        );
        insta::assert_snapshot!("helpers_help", stdout(&run(uv_upx().args(["helpers", "--help"]))));
        insta::assert_snapshot!(
            "collect_help",
            stdout(&run(uv_upx().args([
                "helpers",
                "collect-top-level-dependencies-from-project",
                "--help"
            ])))
        );
    }
}

#[test]
fn helpers_collect_prints_special_cases() {
    let (dir, _) = workspace();
    let output = run(uv_upx()
        .args([
            "helpers",
            "collect-top-level-dependencies-from-project",
            "--only-special-cases",
            "--project",
        ])
        .arg(dir.path()));
    assert!(output.status.success(), "{}", stderr(&output));
    let root_uri = uv_upx::path_uri::path_as_uri(&dir.path().join("pyproject.toml"));
    let member_uri = uv_upx::path_uri::path_as_uri(&dir.path().join("packages/context/pyproject.toml"));
    assert_eq!(
        stdout(&output),
        format!(
            "{root_uri}\n  project.dependencies:\n    context\n----------\n  project.optional-dependencies[cli]:\n    rich\n----------\n====================\n\
             {member_uri}\n  project.dependencies:\n    pydantic==2.0.0\n    httpx\n----------\n====================\n"
        )
    );
    let logs = log_lines(&stderr(&output));
    assert_eq!(
        logs.first().unwrap(),
        "uv_upx.services.collect_top_level_dependencies.collect_top_level_dependencies - INFO - Collecting top level dependencies..."
    );
    assert_eq!(
        logs.last().unwrap(),
        "uv_upx.services.collect_top_level_dependencies.collect_top_level_dependencies - INFO - Done."
    );
}

#[test]
fn helpers_collect_prints_all_dependencies() {
    let pyproject = r#"[project]
name = "demo"
version = "0.1.0"
dependencies = [
    "httpx>=1.0",
    "pydantic>=2.0; python_version >= '3.10'",
]
"#;
    let dir = project(pyproject, LOCK_BEFORE);
    let output = run(uv_upx()
        .args(["helpers", "collect-top-level-dependencies-from-project", "--project"])
        .arg(dir.path()));
    assert!(output.status.success(), "{}", stderr(&output));
    let root_uri = uv_upx::path_uri::path_as_uri(&dir.path().join("pyproject.toml"));
    assert_eq!(
        stdout(&output),
        format!(
            "{root_uri}\n  project.dependencies:\n    httpx>=1.0\n    \
             pydantic>=2.0; python_version >= '3.10'\n----------\n====================\n"
        )
    );
}
