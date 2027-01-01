//! Write a file so that a failure leaves the old content, and the owner and the mode stay.

use std::fs::{File, Metadata, OpenOptions};
use std::io::{Error, ErrorKind, Result, Write};
use std::path::{Path, PathBuf};

use crate::logging;

const LOGGER: &str = "uv_upx.services.toml.replace_file";

/// Replace the file in one step, or write it in place (with a warning) where a rename is refused.
///
/// # Errors
///
/// When the file is read-only or cannot be written; it then holds the old content.
pub fn replace_file(path: &Path, text: &str) -> Result<()> {
    // A link stays a link: the file it names is replaced.
    let target = std::fs::canonicalize(path).unwrap_or_else(|_| path.to_path_buf());
    let old_content = match std::fs::read(&target) {
        Ok(content) => content,
        Err(error) if error.kind() == ErrorKind::NotFound => return rename_over(&target, text, None),
        Err(error) => return Err(error),
    };
    // Nothing to change is not a write, so a rollback passes over a file that was never touched.
    if old_content == text.as_bytes() {
        return Ok(());
    }
    // The rename would replace a protected file all the same.
    if let Err(error) = OpenOptions::new().write(true).open(&target) {
        return Err(match error.kind() {
            ErrorKind::PermissionDenied | ErrorKind::ReadOnlyFilesystem => Error::new(
                error.kind(),
                "it is read-only, so it is not changed. Make it writable (chmod u+w) and run again.",
            ),
            _ => error,
        });
    }

    let metadata = std::fs::metadata(&target)?;
    match rename_over(&target, text, Some(&metadata)) {
        Err(error) if is_refused(&error) => {
            logging::warning(
                LOGGER,
                &format_args!(
                    "{} cannot be replaced in one step (it may be mounted as a single file, or its folder or owner is \
                     protected), so it is written in place. Do not stop the run while it writes.",
                    path.display()
                ),
            );
            write_in_place(&target, text.as_bytes(), &old_content)
        }
        written => written,
    }
}

/// The system does not allow the step at all: a mount point, a protected folder, an owner we may not set.
fn is_refused(error: &Error) -> bool {
    matches!(
        error.kind(),
        ErrorKind::PermissionDenied
            | ErrorKind::ResourceBusy
            | ErrorKind::ReadOnlyFilesystem
            | ErrorKind::CrossesDevices
    )
}

fn rename_over(target: &Path, text: &str, old: Option<&Metadata>) -> Result<()> {
    let mut temporary = target.to_path_buf().into_os_string();
    temporary.push(".uv-upx-tmp");
    let temporary = PathBuf::from(temporary);
    // Left by a killed run. The new one is created, never opened: nobody can put a link to another file there.
    match std::fs::remove_file(&temporary) {
        Err(error) if error.kind() != ErrorKind::NotFound => return Err(error),
        _ => {}
    }
    let written = write_new(&temporary, text, old).and_then(|()| std::fs::rename(&temporary, target));
    if written.is_err() {
        // The first error is the one to report; the temporary file may not exist.
        let _ = std::fs::remove_file(&temporary);
    }
    written
}

fn write_new(temporary: &Path, text: &str, old: Option<&Metadata>) -> Result<()> {
    let mut file = OpenOptions::new().write(true).create_new(true).open(temporary)?;
    file.write_all(text.as_bytes())?;
    if let Some(old) = old {
        keep_owner(&file, old)?;
        // After the owner: a change of the owner can clear mode bits.
        file.set_permissions(old.permissions())?;
    }
    Ok(())
}

#[cfg(unix)]
fn keep_owner(file: &File, old: &Metadata) -> Result<()> {
    use std::os::unix::fs::{MetadataExt, fchown};

    let new = file.metadata()?;
    if (new.uid(), new.gid()) == (old.uid(), old.gid()) {
        return Ok(());
    }
    fchown(file, Some(old.uid()), Some(old.gid()))
}

#[cfg(not(unix))]
#[expect(clippy::unnecessary_wraps, reason = "the same signature as on Unix")]
fn keep_owner(_file: &File, _old: &Metadata) -> Result<()> {
    Ok(())
}

fn write_in_place(target: &Path, content: &[u8], old_content: &[u8]) -> Result<()> {
    overwrite(target, content).inspect_err(|_| {
        // The first error is the one to report.
        let _ = overwrite(target, old_content);
    })
}

fn overwrite(target: &Path, content: &[u8]) -> Result<()> {
    // Not emptied first: on a full disk the old blocks are still there for the old content.
    let mut file = OpenOptions::new().write(true).truncate(false).open(target)?;
    file.write_all(content)?;
    file.set_len(content.len() as u64)
}

#[cfg(all(test, unix))]
#[expect(clippy::unwrap_used, reason = "a test panics on an unexpected value")]
mod tests {
    use std::fs::Permissions;
    use std::os::unix::fs::{MetadataExt, PermissionsExt};

    use super::*;

    const OLD: &str = "a = 1\n";
    const NEW: &str = "a = 22\n";

    fn project() -> (tempfile::TempDir, PathBuf) {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("pyproject.toml");
        std::fs::write(&path, OLD).unwrap();
        (dir, path)
    }

    #[test]
    fn the_mode_and_the_owner_stay() {
        let (dir, path) = project();
        std::fs::set_permissions(&path, Permissions::from_mode(0o660)).unwrap();
        let before = std::fs::metadata(&path).unwrap();

        replace_file(&path, NEW).unwrap();

        let after = std::fs::metadata(&path).unwrap();
        assert_eq!(std::fs::read_to_string(&path).unwrap(), NEW);
        assert_eq!(
            (after.mode(), after.uid(), after.gid()),
            (before.mode(), before.uid(), before.gid())
        );
        assert_ne!(after.ino(), before.ino(), "replaced by a rename");
        assert_eq!(std::fs::read_dir(dir.path()).unwrap().count(), 1);
    }

    #[test]
    fn a_read_only_file_is_refused_and_kept() {
        let (_dir, path) = project();
        std::fs::set_permissions(&path, Permissions::from_mode(0o444)).unwrap();
        if OpenOptions::new().write(true).open(&path).is_ok() {
            return; // Root may write everywhere.
        }

        let error = replace_file(&path, NEW).unwrap_err();

        assert!(error.to_string().contains("read-only"), "{error}");
        assert_eq!(std::fs::read_to_string(&path).unwrap(), OLD);
        replace_file(&path, OLD).unwrap();
    }

    #[test]
    fn a_file_in_a_protected_folder_is_written_in_place() {
        let (dir, path) = project();
        let before = std::fs::metadata(&path).unwrap();
        std::fs::set_permissions(dir.path(), Permissions::from_mode(0o555)).unwrap();
        let root = File::create(dir.path().join("probe")).is_ok();

        let written = replace_file(&path, NEW);
        let between = std::fs::read_to_string(&path);
        let restored = replace_file(&path, OLD);

        std::fs::set_permissions(dir.path(), Permissions::from_mode(0o755)).unwrap();
        written.unwrap();
        assert_eq!(between.unwrap(), NEW);
        restored.unwrap();
        assert_eq!(std::fs::read_to_string(&path).unwrap(), OLD);
        assert!(root || std::fs::metadata(&path).unwrap().ino() == before.ino());
    }

    #[test]
    fn a_refused_rename_is_told_from_a_failed_one() {
        // EPERM, EACCES, EBUSY (a mount point), EXDEV, EROFS; then EIO and ENOSPC.
        for code in [1, 13, 16, 18, 30] {
            assert!(is_refused(&Error::from_raw_os_error(code)), "{code}");
        }
        for code in [5, 28] {
            assert!(!is_refused(&Error::from_raw_os_error(code)), "{code}");
        }
    }
}
