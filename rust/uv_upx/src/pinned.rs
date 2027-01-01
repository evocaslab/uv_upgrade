//! Rewrite pinned constraints on disk before `uv lock --upgrade` (the `with_pinned` profile and the local-segment
//! fallback). The in-memory collection is left as it is, like the Python version: it is written back afterwards.

use crate::collect::CollectedTopLevelDependencies;
use crate::dependency::Operator;
use crate::error::Result;
use crate::toml_access::set_array_string;

/// Marks a local segment in a version, like `1.0.0+foo`.
pub const LOCAL_SEGMENT_CHAR_INDICATOR: char = '+';

/// Change `==` constraints to `>=` in the files, so that `uv lock --upgrade` may move them.
///
/// On retry, keep local `==` pins and convert local `>=` bounds to `==` because uv rejects those bounds.
///
/// # Errors
///
/// When a file cannot be written.
pub fn change_pinned_constraints(
    collected_top_level_dependencies: &CollectedTopLevelDependencies,
    is_ignore_local_segments: bool,
    relax_pinned: bool,
) -> Result<()> {
    let mut copied = collected_top_level_dependencies.clone();

    for py_project in &mut copied.parsed_pyprojects {
        let mut is_have_changes_for_file = false;

        for group in &mut py_project.dependency_groups_parsed {
            for dependency in &mut group.parsed_dependencies {
                let dependency_parsed = &mut dependency.parsed;

                let mut is_have_changes_for_dependency = false;
                for version_constraint in &mut dependency_parsed.version_constraints {
                    let pin_local =
                        is_ignore_local_segments && version_constraint.version.contains(LOCAL_SEGMENT_CHAR_INDICATOR);
                    if pin_local && version_constraint.operator.is_put_if_different() {
                        version_constraint.operator = Operator::Equal;
                        is_have_changes_for_dependency = true;
                    } else if relax_pinned
                        && !pin_local
                        // `>=1.2.*` is not valid: only `==` and `!=` take a wildcard.
                        && !version_constraint.version.ends_with(".*")
                        && version_constraint.operator.is_pinned_allowed_to_change()
                    {
                        version_constraint.operator = Operator::GreaterOrEqual;
                        is_have_changes_for_dependency = true;
                    }
                }

                if is_have_changes_for_dependency {
                    if let Some(array) = group.group.array_mut(&mut py_project.pyproject.doc) {
                        set_array_string(array, dependency.index_in_group, &dependency_parsed.get_full_spec());
                    }
                    is_have_changes_for_file = true;
                }
            }
        }

        if is_have_changes_for_file {
            py_project.pyproject.save()?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::change_pinned_constraints;
    use crate::collect::{CollectOptions, collect_top_level_dependencies};

    #[test]
    fn retry_pins_local_versions_and_relaxes_other_pins() -> Result<(), Box<dyn std::error::Error>> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("pyproject.toml");
        let original = r#"[project]
name = "demo"
version = "0.1.0"
dependencies = ["foo==1.0+cpu", "bar>=2.0+cpu", "baz==3.0"]
"#;
        std::fs::write(&path, original)?;
        let collected = collect_top_level_dependencies(dir.path(), CollectOptions::default())?;

        change_pinned_constraints(&collected, true, true)?;

        assert_eq!(
            std::fs::read_to_string(path)?,
            original.replace("bar>=", "bar==").replace("baz==", "baz>=")
        );

        // The default profile moves no `==` pin.
        std::fs::write(dir.path().join("pyproject.toml"), original)?;
        change_pinned_constraints(&collected, true, false)?;
        assert_eq!(
            std::fs::read_to_string(dir.path().join("pyproject.toml"))?,
            original.replace("bar>=", "bar==")
        );
        Ok(())
    }

    #[test]
    fn a_wildcard_pin_is_not_relaxed() -> Result<(), Box<dyn std::error::Error>> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("pyproject.toml");
        let original = r#"[project]
name = "demo"
version = "0.1.0"
dependencies = ["foo==1.2.*", "bar==3.0"]
"#;
        std::fs::write(&path, original)?;
        let collected = collect_top_level_dependencies(dir.path(), CollectOptions::default())?;

        change_pinned_constraints(&collected, false, true)?;

        assert_eq!(std::fs::read_to_string(path)?, original.replace("bar==", "bar>="));
        Ok(())
    }
}
