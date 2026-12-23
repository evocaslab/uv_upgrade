//! The machine-readable result of one upgrade run (`upgrade run --json`), the same text as the Python `run_report`.

use std::path::{Path, PathBuf};
use std::process::Stdio;

use serde::Serialize;

use crate::dependency::{ChangesItem, DependencyParsed};

/// Raised when a field is removed or changes its meaning; a new field keeps it.
pub const SCHEMA_VERSION: u32 = 1;

/// How the run ended.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum RunStatus {
    /// Constraints were changed and kept.
    Updated,
    /// Nothing to change.
    #[default]
    Unchanged,
    /// `--dry-run`: everything was rolled back.
    DryRun,
    /// A step failed; see `error` and `rolled_back`.
    Failed,
}

/// One rewritten dependency.
#[derive(Debug, Serialize)]
pub struct ChangeRecord {
    /// The `pyproject.toml`, relative to the project root, with `/`.
    pub file: String,
    /// The package name.
    pub package: String,
    /// The version constraints before; empty when there were none.
    pub old: String,
    /// The version constraints after.
    pub new: String,
}

/// One `uv` call.
#[derive(Debug, Serialize)]
pub struct UvStep {
    /// The command line.
    pub command: String,
    /// Whether it exited with 0.
    pub ok: bool,
}

/// Filled while the upgrade runs. The skipped fields steer the run and are not printed.
#[derive(Debug, Serialize)]
pub struct RunReport {
    /// See [`SCHEMA_VERSION`].
    pub schema_version: u32,
    /// How the run ended.
    pub status: RunStatus,
    /// What the run wrote to the files. With `rolled_back`, none of it is left on disk.
    pub changes: Vec<ChangeRecord>,
    /// The `uv` calls in order.
    pub uv_steps: Vec<UvStep>,
    /// Whether the files were restored.
    pub rolled_back: bool,
    /// The first failure.
    pub error: Option<String>,
    #[serde(skip)]
    project_root_path: PathBuf,
    #[serde(skip)]
    json_output: bool,
}

fn constraints(dependency: &DependencyParsed) -> String {
    dependency
        .version_constraints
        .iter()
        .map(ToString::to_string)
        .collect::<Vec<_>>()
        .join(",")
}

impl RunReport {
    /// An empty report of a run in `project_root_path`.
    #[must_use]
    pub fn new(project_root_path: &Path, json_output: bool) -> Self {
        Self {
            schema_version: SCHEMA_VERSION,
            status: RunStatus::default(),
            changes: Vec::new(),
            uv_steps: Vec::new(),
            rolled_back: false,
            error: None,
            project_root_path: project_root_path.to_path_buf(),
            json_output,
        }
    }

    /// Where `uv` writes its stdout: with `--json`, stderr, so that stdout holds the result alone.
    #[must_use]
    pub fn uv_stdout(&self) -> Stdio {
        if self.json_output {
            Stdio::from(std::io::stderr())
        } else {
            Stdio::inherit()
        }
    }

    /// Record the changes written to one `pyproject.toml`.
    pub fn add_changes(&mut self, py_project_path: &Path, changes: &[ChangesItem]) {
        let file = py_project_path
            .strip_prefix(&self.project_root_path)
            .unwrap_or(py_project_path)
            .components()
            .map(|component| component.as_os_str().to_string_lossy())
            .collect::<Vec<_>>()
            .join("/");
        self.changes.extend(changes.iter().map(|change| ChangeRecord {
            file: file.clone(),
            package: change.from_item.get_name().to_owned(),
            old: constraints(&change.from_item),
            new: constraints(&change.to_item),
        }));
    }

    /// Record one `uv` call.
    pub fn add_uv_step(&mut self, args: &[&str], ok: bool) {
        self.uv_steps.push(UvStep {
            command: format!("uv {}", args.join(" ")),
            ok,
        });
    }
}
