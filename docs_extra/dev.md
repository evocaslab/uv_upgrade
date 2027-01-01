# Dev

## Uv install or update

<https://docs.astral.sh/uv/getting-started/installation/>

```bash
if ! command -v uv &> /dev/null; then
    # Download, read, then run (no pipe into a shell).
    curl -LsSf -o uv-install.sh https://astral.sh/uv/install.sh
    sh uv-install.sh && rm uv-install.sh
else
    uv self update;
fi

uv --version
```

## Ruff install or update

<https://docs.astral.sh/ruff/installation/>

```bash
if ! command -v ruff &> /dev/null; then
    uv tool install ruff
else
    uv tool upgrade ruff
fi

ruff --version
```

## Install prek for pre-commit hooks

Needed for automatic linting.

```shell
if ! command -v prek &> /dev/null; then
    uv tool install prek
else
    uv tool upgrade prek
fi

prek --version
```

## Rust toolchain (cargo)

Needed for the Rust port in `rust/uv_upx` (`cargo fmt`, `cargo clippy` and `cargo test`, all run by `just q-check`).
Install Rust 1.88+ with the `rustfmt` and `clippy` components via [rustup](https://rustup.rs/):

```shell
rustup component add rustfmt clippy
cargo --version
```

## Task runner

[just](https://just.systems) (>= 1.40; e.g. `uv tool install rust-just`) is the entry point: `just` lists the recipes,
and the `format-justfile` prek hook needs it on `PATH`. The poe tasks in `pyproject.toml` still work.

| Recipe                 | What it does                                                                                     |
| ---------------------- | ------------------------------------------------------------------------------------------------ |
| `just dev-sync`        | `uv sync --all-packages`                                                                         |
| `just dev-hooks`       | `prek install`                                                                                   |
| `just q-check`         | full gate: prek hooks (incl. cargo fmt and clippy), pytest, basedpyright, mypy, cargo test       |
| `just q-lint`          | ruff with unsafe fixes, by hand (review `git diff`)                                              |
| `just q-fast`          | prek hooks only                                                                                  |
| `just q-test`          | pytest                                                                                           |
| `just q-test-rust`     | cargo test for `rust/uv_upx` (parity tests need the venv from `just dev-sync`)                   |
| `just rel-build`       | clean `dist` (except `.gitignore`) and `uv build`                                                |
| `just rel-check [tag]` | fails unless the tag (default `v<version>`) equals the version and the changelog has its section |
| `just rel-notes <ver>` | prints that version's changelog section (the GitHub release notes)                               |
| `just release`         | checks, runs the gate, tags `v<version>` on `main` and pushes the tag (alias `rel-tag`)          |

## Create venv

```bash
just dev-sync
```

or `uv sync --all-packages`.

## Register pre-commit hooks

Make this after cloning the repository.

```shell
prek install
```

or, if you have pre-commit hooks installed before prek:

```shell
prek install --overwrite
```

Make this each time after cloning the repository.

Don't need to do it after changing the hooks, commit or pull.

## New worktree and commit limit

With the [HQ](https://github.com/evocaslab/hq) CLI installed, prepare a new worktree once, then commit through it:

```shell
hq repos-prepare "$(git rev-parse --show-toplevel)"
```

`prepare` fetches the hook environments and runs the commands of `dev-flow.toml` (a `cargo check`), so the first commit
does not compile from nothing. `hq repos-commit` reports a commit over 15 s and stops it at 30 s. Without that CLI,
plain `git commit` runs the same hooks with no time limit. The CI jobs are limited by `timeout-minutes`.

## Run pre-commit hooks

If needed, run them manually.

```shell
just q-fast
```

(`prek run --all-files`). `just q-check` runs the full gate: the `prek` hooks (including `cargo fmt` and
`cargo clippy`), `pytest`, `basedpyright`, `mypy` and `cargo test`. Useful after changing the hooks, or to check that
everything passes before committing.

Tools `just q-check` needs on `PATH` (after `just dev-sync` creates the venv with `pytest`, `basedpyright`, `mypy`,
`typer`, `mdremotifier` and the Python CLI for the Rust parity tests):

- `just` (>= 1.40; runs the recipe and the `format-justfile` hook)
- `prek` (runs the pre-commit hooks)
- `uv` (runs the Python checks and local hooks, and installs the Python interpreter pinned in `.python-version` if needed)
- `cargo` with the `rustfmt` and `clippy` components (Rust >= 1.88 via [rustup](https://rustup.rs/); runs `cargo fmt`,
  `cargo clippy` and `cargo test`)
- `node` (Node.js LTS, <https://nodejs.org>; needed by the `markdownlint` and `prettier` hooks)
- `git` (required by `prek` and hooks such as `gitleaks`)
- `bash` (required by `justfile` and local hooks such as `needs-fresh` and `scripts/readme-remotified.sh`; Git Bash or
  WSL on Windows)

## Update dependencies

### Install/Update updater

```shell
if ! command -v uv-upx &> /dev/null; then
    uv tool install uv-upx
else
    uv tool upgrade uv-upx
fi

uv-upgrade --version
```

### Update dependencies (before a release)

```shell
cd $(git rev-parse --show-toplevel) &&\
uv-upgrade
```

## Install app system-wide in Development mode

For system-wide usage during development, run this command from the repository directory:

```shell
cd $(git rev-parse --show-toplevel) &&\
uv tool install --editable .
```

## Release (tag-triggered)

Pushing a tag `vX.Y.Z` runs `.github/workflows/release.yml`: it checks the tag against the version, runs the tests
(on Linux, and the macOS jobs of `nightly-macos.yml`), builds, publishes to PyPI with trusted publishing (no token; job
`environment: release`) and creates the GitHub release from the changelog section. There are no local PyPI
credentials: do not run `uv publish`.

macOS is tested nightly (`nightly-macos.yml`) and before publishing, not on pull requests or `main`. By hand:
`gh workflow run nightly-macos.yml -R evocaslab/uv_upgrade`. GitHub sometimes gives no macOS runner: the job shows as
cancelled, `verdict` says "NOT RUN", and nothing is published; rerun it with
`gh run rerun <run-id> -R evocaslab/uv_upgrade --failed`.

1. Update dependencies (see above), land the user-visible changes with their `CHANGELOG.md` lines under `Unreleased`.
2. `uv version --bump minor` (or `patch`), set the same `version` under `[workspace.package]` in `Cargo.toml`,
   `just dev-sync`; rename `Unreleased` to `[X.Y.Z] - date` in
   `CHANGELOG.md`, add a fresh `Unreleased` and the compare links; `just q-check`; commit and push to `main`.
3. Wait for green CI on `main` (and the last `nightly` and `nightly-macos` runs), then `just release`.
4. Watch `gh run list -R evocaslab/uv_upgrade --workflow release.yml`; check <https://pypi.org/project/uv-upx>.

One-time setup (PyPI, by the maintainer): trusted publisher for project `uv-upx`: owner `evocaslab`, repository
`uv_upgrade`, workflow `release.yml`, environment `release`. Until it exists the `publish` job fails; after adding it,
`gh run rerun <run-id> -R evocaslab/uv_upgrade --failed`.

`README.remotified.md` (the PyPI readme, `readme` in `pyproject.toml`) is generated from `README.md` by the
`mdremotifier` prek hook, which `just q-check` and CI run with `--all-files`; commit it with README changes.
`scripts/readme-remotified.sh build` pins its links to the tag of the pyproject version (`blob/vX.Y.Z/`), so the PyPI
page of a release opens that release's files; between releases they point at the last tag (a file added since then
opens only after the next bump, which regenerates the links). `just rel-check` fails on a link that is not absolute,
on a link to `main`, and on `twine check --strict` of a fresh build.

Its upstream "Linux-like environment" note is about `pexpect` in mdremotifier's own dev tests, not the CLI used here;
the hook script itself needs bash (Git Bash or WSL on Windows).
