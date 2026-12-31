---
name: uv-upx
description: Upgrade the dependency constraints in pyproject.toml of a uv project or workspace with uv-upx. Use when the user asks to bump or raise Python dependency floors to the locked versions in a uv-managed project.
---

# uv-upx

Run it in the project or workspace root (the folder with the top `pyproject.toml`):

| Goal                                                | Command                                    |
| --------------------------------------------------- | ------------------------------------------ |
| Raise `>=` floors to the locked versions, then sync | `uv-upgrade`                               |
| Same, without `uv sync` (relock only)               | `uv-upx upgrade run --no-sync`             |
| Show the changes, keep nothing                      | `uv-upx upgrade run --dry-run`             |
| Leave dependencies without a constraint alone       | `uv-upx upgrade run --keep-unconstrained`  |
| Also move `==` pins                                 | `uv-upx upgrade run --profile with_pinned` |
| Read the result as JSON (add to any row above)      | `uv-upx upgrade run --json`                |

Install it with `uv tool install uv-upx`. Upper bounds (`<`, `<=`, `~=`) are kept on purpose. A failed run restores
`pyproject.toml` and `uv.lock`.

Check the result with `--json` (one object on stdout, logs on stderr; not in version 0.5.0 and older):

- `status`: `updated`, `unchanged`, `dry_run` or `failed`.
- `changes`: `file`, `package`, `old`, `new`. With `rolled_back: true`, none of them is left on disk.
- `uv_steps`: `command` and `ok`. `error`: the first failure, else `null`.

Exit codes (with or without `--json`, in both the Python and Rust CLIs):

- `0`: success (`updated`, `unchanged`, or `dry_run`).
- `1`: a failed update or rollback (with `--json`, stdout still has the JSON object with `status: "failed"` and
  `error`), or an error before the update starts (for example missing `uv.lock` or invalid TOML; no JSON, read stderr).
- `2`: a usage error (for example unknown flags, `--json` with `--interactive`, or a missing subcommand; no JSON, read
  stderr).

Without `--json`, check `git diff` on the `pyproject.toml` files: only constraints change, comments and layout stay.

## Rules

- This skill runs no scripts and fetches nothing; it tells you which command or API to use.
- Read the README before you change how the project is used; the repo's own rules for agents are in AGENTS.md.
