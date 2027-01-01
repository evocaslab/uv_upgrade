# uv-upx: instructions for AI agents

`uv-upx` (PyPI; commands `uv-upx` and `uv-upgrade`) upgrades dependency constraints in the `pyproject.toml` of uv
projects and workspaces. Two implementations live side by side until the switch-over: the Typer CLI in `src/uv_upx/`
(Python 3.14, pydantic, tomlkit; what PyPI ships) and its port in `rust/uv_upx/` (clap, toml_edit; the same
commands, flags, log lines and file edits).

- The README is the front door: it starts with how to run the repo and is updated in the same commit as any change to a command, recipe, config key, check or layout; run its Quick start once before landing ([HQ docs-match-code](https://github.com/evocaslab/hq/blob/main/practices/docs-match-code.md#the-readme-is-the-front-door)).

## Layout

- `src/uv_upx/`: the package (`cli/`, `services/`, ...). Tests sit next to the code in `tests/` folders
  (`src/uv_upx/**/tests/`).
- `docs_extra/`: dev notes (`dev.md`: setup, release) and generated CLI help (`cli_help_*.md`).
- `README.md` is the source; `README.remotified.md` (the PyPI readme) is generated from it.
- `rust/uv_upx/`: the Rust crate (root `Cargo.toml` is the workspace). Unit tests sit in the modules, the CLI and
  parity tests in `rust/uv_upx/tests/` (`parity.rs` runs both CLIs on the same fixtures and needs the venv).
  `rust/uv_upx/pyproject.toml` is the maturin wheel of the binaries, not a uv workspace member. State, distribution
  plan and switch-over checklist: `docs_extra/rust_rework.md`. The old `features/rust` branch is superseded.
- The repo is small and personal: no review is needed, but `main` takes a change only by a pull request with the
  required check `gate`. Read-only questions need no branch.

## Commands

[just](https://just.systems) is the entry point (`just` lists recipes); the poe tasks in `pyproject.toml` still work.

- `just q-check`: the full gate (`prek run --all-files` with `SKIP=pre-commit-update`, incl. `cargo fmt` and
  `cargo clippy -D warnings`, then pytest, basedpyright, mypy, `cargo test`, each once). It must pass before committing.
- `just q-fast`: prek hooks only (cheap fixers and linters; basedpyright is a pre-push hook), for the edit loop.
  `just q-test`: pytest. `just q-test-rust`: cargo test. `just q-lint`: `ruff check --fix --unsafe-fixes` by hand;
  review `git diff` after.
- Hooks: shellcheck (`shellcheck-py`, `.shellcheckrc` `enable=all`), markdownlint (`.markdownlint.yaml`), format-justfile.
  `just dev-hooks` installs the commit and push hooks.
- `just q-secrets`: gitleaks over the whole history (the commit hook scans staged changes); a real hit is rotated,
  never allowlisted.
- `just dev-sync`: `uv sync --all-packages`. `just rel-build`: clean `dist/` and build.
  `just rel-check`, `just rel-notes`, `just release` (alias `rel-tag`): release.
- Prek fixers rewrite files; run the gate again until it passes.
- Never commit the version bump of the `pre-commit-update` hook unasked.

## Code rules

- Fully typed; basedpyright `all`, mypy `strict` + the pydantic plugin, ruff `ALL`. Fix the warning, do not silence it: fix the code,
  make the types stricter (validate at the boundary into a pydantic model), restructure, and only then suppress one
  line with the rule code and a reason. Turning a rule off in the config needs a reason comment.
- Rust: `clippy::pedantic` warns and warnings fail (`-D warnings`), `unsafe_code` is forbidden, `unwrap`/`expect`
  outside tests and every `#[expect]` need a reason. Same spirit: fix the code before suppressing.
- Every behaviour change comes with a test in the nearest `tests/` folder. While both implementations exist, a
  behaviour change lands in both, with the parity test covering it.
- When the CLI changes (options, help text), run the gate: the prek hooks regenerate `docs_extra/cli_help_*.md` and
  `README.remotified.md`; commit them. Update `README.md` by hand when usage changes.
- Do not edit generated files by hand.
- Refactoring: a countable smell is a ruff/radon/vulture finding, not an opinion; a real finding becomes an item in
  HQ's backlog (`backlog_file`). No refactor without a characterization test first, in its own `refactor:` commit, tests untouched
  ([HQ refactoring-and-smells](https://github.com/evocaslab/hq/blob/main/practices/refactoring-and-smells.md)).
- TDD: a behaviour starts with a failing test; version parsing and dependency rewriting also have hypothesis
  properties (`services/dependency_up/tests/test_properties.py`)
  ([HQ tdd](https://github.com/evocaslab/hq/blob/main/practices/tdd.md)).
- Boundaries: uv owns resolving, the lock and the environment; uv-upx owns the constraint rewrite
  (`docs_extra/boundaries.md`). Do not split the package or write the lock file
  ([HQ service-boundaries](https://github.com/evocaslab/hq/blob/main/practices/service-boundaries.md)).
- Change repo files with the Edit and Write tools, never `cat >`, `sed -i` or a heredoc through Bash: the command guard
  denies them and every denial costs a turn. For a change in many files, Write a script and run it. Reasons:
  [practices/agent-instructions.md](https://github.com/evocaslab/hq/blob/main/practices/agent-instructions.md).
- Conformance: edit-rule-present, dev-flow
- Development flow: this repo follows [HQ dev-flow](https://github.com/evocaslab/hq/blob/main/practices/dev-flow.md)
  (kind: library, a uv tool on PyPI; release by tag `vX.Y.Z`); its path, with the tiers it lacks, is the Atlas model
  `docs/architecture/dev-flow/`, updated with any change to hooks, workflows or release recipes.
- T0 commit: the `prek` commit hooks, through `hq repos-commit` where the HQ CLI is installed (limit 15 s, stopped at
  30 s; a plain `git commit` has no limit); run `hq repos-prepare <worktree>` before the first commit. T1 push: the
  `pre-push` hooks, advisory. T2 landing: a pull request with the
  required check `gate`. T3 after merge: `ci.yml` and `dev-flow.yml` on `main` (Linux, Windows). T4 nightly: `nightly.yml`
  (`just q-check` and `just q-secrets` on `main`) and `nightly-macos.yml` (the macOS tests, which run on no pull request
  or `main` push; `release.yml` runs them again before publishing). A red T3 or T4 blocks a deploy and a release tag,
  never a landing.
- A refusal at commit or landing is fixed at its cause on the branch, then run again. Never `--no-verify` or `SKIP=`,
  never a hand-written push to main; a weakened gate needs a `Gate-change:` line.
- WIP is committed and pushed to the work branch too. An unlanded or WIP branch merges `origin/main` first, then
  continues, and lands only by the dev flow.
- `needs.yaml` states what the repo needs per context (run, develop, test, ci, release); add a need in the same commit
  that introduces it. `needs` is an installed app (`evocaslab-needs`, pinned where the hooks call it). The table in
  `docs/needs.md` is generated by `needs render`; the `needs-fresh` hook checks it.
  [HQ needs-by-context](https://github.com/evocaslab/hq/blob/main/practices/needs-by-context.md)

## Release

Details in `docs_extra/dev.md` ("Release"). Releases are tag-triggered: `.github/workflows/release.yml` publishes to
PyPI by trusted publishing and creates the GitHub release; there are no local credentials, never `uv publish`.

- The maintainer has allowed releasing when there are user-visible changes since the last tag (SemVer: feature or
  breaking = minor, fix = patch; tooling-only changes are no release). Update `CHANGELOG.md` with every
  user-visible change.
- Bump with `uv version --bump …` and `just dev-sync`, turn `Unreleased` into the new section, land it, wait for green
  CI on `main`, then `just release` (`just rel-check` fails when the tag differs from the version or the changelog
  has no section).
- Actions are pinned by full SHA with a `# vX.Y.Z` comment; zizmor and Dependabot (7-day cooldown) keep them honest.
- `uv` has `exclude-newer = "7 days"`: a dependency floor must not be younger than a week.

## Reasoning

- To find HQ practices or backlog items, call the `hq` MCP tools first (`practices_for`, `practices_get`,
  `practices_search`, `backlog_list`, `backlog_get`; load them with ToolSearch `hq`); fall back to the HQ checkout's
  files and `just` when the server is not connected.
  [Reasoning](https://github.com/evocaslab/hq/blob/main/practices/agent-instructions.md#use-the-mcp-for-practices-and-tasks).
- A judgment call for the maintainer is a `maintainer-question` GitHub issue with a stated default, never a stop: take
  the safe, easy to undo option meanwhile (`maintainer-questions.md` below).

Shared best practices and the reasons behind these rules: <https://github.com/evocaslab/hq/tree/main/practices>
(`quality-gate.md`, `lint-strictness.md`, `just-task-runner.md`, `gitignore-and-ide.md`,
`releases-and-versions.md`, `supply-chain-security.md`, `maintainer-questions.md`).
