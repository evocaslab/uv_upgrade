# Changelog

All notable changes to `uv-upx` are listed here. Format: [Keep a Changelog](https://keepachangelog.com/),
versions: [SemVer](https://semver.org/) (breaking or new feature = minor while `0.x`).

## [Unreleased]

### Changed

- **Breaking:** a failed update or rollback exits with code 1. Before, it exited with 0, so a script or a CI job took it
  for a success.

### Fixed

- The Python CLI now displays folder and group names containing characters such as `&` and `<` literally in
  `--interactive` prompts without failing to parse the prompt.
- The Python CLI reads `uv.lock` as UTF-8, so non-ASCII content works on Windows with a non-UTF-8 locale.
- A constraint on a version with an epoch, such as `foo>=1!2.0`, no longer stops the run with
  `Invalid version constraint`.
- `--profile with_pinned` preserves wildcard pins such as `foo==1.2.*` both before and after locking. Previously,
  it could produce an invalid lower bound or replace the wildcard with the exact locked version.
- When uv rejects a local version such as `1.0+cpu`, `--profile with_pinned` now keeps it pinned on retry so
  other pins can still upgrade.
- The retry for a rejected local version no longer relaxes `==` pins without `--profile with_pinned`.
- A workspace whose `members` match the root no longer lists the root `pyproject.toml` twice.
- In the Rust CLI, Ctrl-C during `uv lock` or `uv sync` now restores the original `pyproject.toml` files and `uv.lock`.
- A dry run or a rollback leaves the line ends of the files as they were. Before, CRLF became LF on Linux and macOS,
  and LF became CRLF on Windows.
- A write that fails or is interrupted leaves the old file: each file is written beside itself and then renamed. The
  owner and the mode stay. Where the system refuses the rename (a file mounted on its own into a container, say), the
  file is written in place, with a warning, and the old content is put back if that write fails.
- A read-only file is not replaced: the run says which file and exits 1.
- In the Rust CLI, when `--profile with_pinned` cannot rewrite one file of a workspace, the files rewritten before it
  are restored, and `--json` reports the failure and the rollback.
- `helpers collect-top-level-dependencies-from-project` lists all dependencies when `--only-special-cases` is absent.
  Before, it printed nothing without that flag.

## [0.6.0] - 2026-12-29

### Added

- `upgrade run --json` (and `uv-upgrade --json`): one JSON result with a `schema_version` on stdout, listing each
  changed constraint, the `uv` steps, whether the files were rolled back and the error. Logs and `uv` output go to
  stderr. Not with `--interactive`.

### Changed

- README: a light and dark banner with the project's mark, built from `brand/`.
- README: a maturity line and a docs map with links to the decision records and the security policy.
- Git history rewritten on 2026-11-28 to replace a personal commit e-mail: every commit SHA changed, and the tags
  (`v0.5.0` and the `archive/` tags) keep their names but point at the rewritten commits. Released packages on PyPI
  are unchanged. A clone from before that date needs `git fetch --force --tags` and a reset of `main`.
- The repository moved to <https://github.com/evocaslab/uv_upgrade> on 2026-11-29; GitHub redirects the old
  `Alirex/uv_upgrade` links.
- The Rust port (`rust/uv_upx`, same commands and results, checked by parity tests) is now on `main` beside the
  Python package; PyPI still ships the Python version until the switch-over (`docs_extra/rust_rework.md`).
- Dependencies upgraded (`uv lock --upgrade`); nothing in the CLI changed.
- README: a before/after example on the first screen, badges, one H1; the behaviour notes moved to
  `docs_extra/behaviour.md`. The PyPI page links to the files of its release tag, not `main`.

### Fixed

- `--dry-run` no longer runs `uv sync`: it neither creates nor changes `.venv`. In a fresh clone it installed every
  dependency before, although it says that no changes were made. The JSON result lists no `uv sync` step then.
- Ctrl-C during an upgrade restores `pyproject.toml` and `uv.lock`. Before, they stayed changed, even with `--dry-run`,
  and `--profile with_pinned` left every `==` as `>=`.
- A package that `uv.lock` holds at two versions (one per Python version, say) is left as it is, with a warning. Before,
  every line of it got the same version, and the upgrade could fail or drop the older Python.
- A constraint equal to the locked version by its numbers (`>=1.0` with `1.0.0` locked) is no longer rewritten.

## [0.5.0] - 2026-10-25

### Added

- `--keep-unconstrained`: a dependency written without a version constraint is left alone (by default it gets
  `>=<locked version>`).
- `--version` for `uv-upx`; `uvx` usage of the short command is documented.

### Changed

- Workspace members are skipped when upgrading dependencies.

### Fixed

- The fallback for versions with a local segment (`1.2.3+cpu`).

## [0.4.3] and earlier

See the git history.

[Unreleased]: https://github.com/evocaslab/uv_upgrade/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/evocaslab/uv_upgrade/releases/tag/v0.6.0
[0.5.0]: https://github.com/evocaslab/uv_upgrade/releases/tag/v0.5.0
