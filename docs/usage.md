# Usage

## Install and remove

To install, or upgrade an installed copy (from any directory except the project directory):

```shell
if ! command -v uv-upx &> /dev/null; then
    uv tool install uv-upx
else
    uv tool upgrade uv-upx
fi

uv-upgrade --version
```

Check that it is installed: `uv tool list --show-python`. Remove it with all data: `uv tool uninstall uv-upx`.

Releases: [PyPI](https://pypi.org/project/uv-upx/). See also
[the development install](../docs_extra/dev.md#install-app-system-wide-in-development-mode).

## Run without installing

```shell
uvx uv-upx
```

Or the short command with uvx:

```shell
uvx --from uv-upx uv-upgrade
```

`uvx uv-upgrade` (without `--from uv-upx`) runs a different package,
[uv-upgrade](https://pypi.org/project/uv-upgrade/), not this one.

## Commands

Run it in the folder with the `pyproject.toml` (the project or workspace root):

```shell
uv-upgrade
```

or

```shell
uv-upx upgrade run
```

It is the same. But `uv-upx` provides more features.

The common cases:

- `>=` constraints move to the locked version; `==`, `<`, `<=`, `~=` and other upper bounds are left alone.
- A dependency without a constraint gets `>=<locked version>`; `--keep-unconstrained` leaves it alone.
- `--profile with_pinned` also upgrades `==` pins; `--interactive` asks to accept or reject each change.

Comments and formatting in `pyproject.toml` are kept, and a failed run rolls back `pyproject.toml` and `uv.lock`. Every
rule, with examples: [behaviour](../docs_extra/behaviour.md).

## JSON result

Available from 0.6.0.

For scripts and agents, `uv-upgrade --json` (or `uv-upx upgrade run --json`) prints one JSON object on stdout; the logs
and the output of `uv` go to stderr. It does not work with `--interactive`.

```json
{
  "schema_version": 1,
  "status": "updated",
  "changes": [
    {
      "file": "pyproject.toml",
      "package": "httpx",
      "old": ">=0.24.0",
      "new": ">=0.28.1"
    }
  ],
  "uv_steps": [
    { "command": "uv lock --upgrade", "ok": true },
    {
      "command": "uv sync --all-groups --all-extras --all-packages",
      "ok": true
    }
  ],
  "rolled_back": false,
  "error": null
}
```

- `status`: `updated`, `unchanged`, `dry_run` or `failed`.
- `changes`: what the run wrote. `file` is relative to the project root; `old` and `new` are the version constraints
  (`old` is empty when there was none). With `rolled_back: true`, none of it is left on disk.
- `uv_steps`: the `uv` commands in order. `rolled_back`: the files were restored.
- `error`: the first failure, else `null`.

A failed update or rollback exits with code 1, with or without `--json`; `status` is `failed`. An error before the
update starts (no `uv.lock`, invalid TOML) exits non-zero and prints no JSON.

## Get help

You can run commands with the `--help` flag with more details.

Exported versions:

- for `uv-upgrade`:
  - [cli_help_simple.md](../docs_extra/cli_help_simple.md)
- for `uv-upx`:
  - [cli_help_advanced.md](../docs_extra/cli_help_advanced.md)

## Install CLI completion (optional)

This will install completion for the current shell. Available after restarting the shell.

for `uv-upgrade`:

```shell
uv-upgrade --install-completion
```

for `uv-upx`:

```shell
uv-upx --install-completion
```

Note: relatively safe to run multiple times. It just adds extra newlines to your shell config when run multiple times.
