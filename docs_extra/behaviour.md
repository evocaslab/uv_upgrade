# Behaviour

How `uv-upx` treats each kind of dependency constraint. The [README](../README.md) shows the common cases.

## Uv as a source of truth

In order, a run executes:

1. `uv lock --upgrade` to resolve the newest compatible versions into `uv.lock` (runs even with `--no-sync` or
   `--dry-run`).
2. Read the locked dependency versions from `uv.lock` and write the updated constraints into the `pyproject.toml` files
   in their related groups.
3. Finalize (when at least one constraint changed): run `uv sync --all-groups --all-extras --all-packages` (without
   `--upgrade`) to re-check `uv.lock` and sync the environment.

How flags change or skip those `uv` commands:

- `--no-sync`: skips `uv sync` and runs `uv lock` (without `--upgrade`) in step 3 instead; also skips
  `uv sync --frozen` on rollback.
- `--dry-run`: skips step 3 (neither `uv sync` nor the second `uv lock` runs) and skips `uv sync --frozen` on rollback,
  restoring `pyproject.toml` and `uv.lock` at the end.

On rollback (on failure, when nothing changed, or on Ctrl-C), the original `pyproject.toml` and `uv.lock` files are
restored, and `uv sync --all-groups --all-extras --all-packages --frozen` runs unless `--no-sync` or `--dry-run` is
set.

So, the main responsibility for dependencies resolution is on `uv`.

## Workspace support

It works with workspaces. At least for some basic cases.

Respects:

- both `members` and `exclude` sections.
- glob-based patterns.

## Normalize dependencies names

For example:

- `TOMLKit` -> `tomlkit`
- `Pydantic` -> `pydantic`
- `pyTEST_BenchMark` -> `pytest-benchmark`

## Updates simple dependencies

Updates `>=` dependencies. Like `bla>=2.0.0`.

Because, in this case, we can simply put the new version instead of the old one.

Update the similar part of the constraint in the multi-constraint.

A constraint equal to the locked version by its numbers (`>=1.0` with `1.0.0` locked) is left as written.

## Skip pinned versions and upper bounds

It doesn't touch pinned versions. Like `bla==2.0.0`.

It doesn't touch upper bounds. Like:

- `bla<=2.0.0`
- `bla~=2.0.0`

## Respect simple ranges and some combined constraints

It respects simple dependency ranges. Like `bla>=1.0.0,<2.0.0`.

It moves the lower bound to the new version.

In fact, it handles any part of the constraint with a supported operator.

## Respect extras

It respects extras. Like `bla[dev]>=1.0.0;python_version>="3.14"`.

## Fix undefined constraints with lower bound to the new version

It sets undefined lower bounds to the new version.

For example, before:

```toml
dependencies = [
    "foo>=1.0.0",
    "bla",
]
```

After:

```toml
dependencies = [
    "foo>=1.0.0",
    "bla>=2.0.0",
]
```

To keep such dependencies as they are, run with `--keep-unconstrained`:

```shell
uv-upgrade --keep-unconstrained
```

Then only the dependencies that already have a constraint are updated.

## Skip unhandled constraints

It skips unhandled and complex constraints. Like:

- `bla<1.0.0`

## Skip packages locked at several versions

`uv.lock` can hold two versions of one package, for example one for old Python versions and one for new:

```toml
dependencies = [
    "numpy>=1.26; python_version < '3.11'",
    "numpy>=2.0; python_version >= '3.11'",
]
```

Such lines are left as they are, with a warning that names the locked versions. Raise them by hand.

## Style preservation

It preserves comments in the `pyproject.toml` file. Like here:

```toml
dependencies = [
    # Better classes and data validation
    "pydantic>=2.12.5",
    # TOML parser and writer with preserved formatting
    "tomlkit>=0.13.3",
    # CLI app framework
    "typer>=0.20.0",
]
```

## Rollback

If something goes wrong, it rolls back the changes to the `pyproject.toml` and `uv.lock` files.

`--dry-run` restores the same files at the end. It runs `uv lock --upgrade` but never `uv sync`, so `.venv` is not
created or changed.

Ctrl-C does the same, then stops with a non-zero exit code. Without `--no-sync` or `--dry-run` the environment is synced
back too; a second Ctrl-C skips that, the files are already restored.

Each file is written beside itself and then renamed, so a stopped run never leaves half a file; the owner and the mode
stay. Where the system refuses that (a file mounted on its own into a container, a protected folder, an owner that may
not be set), the file is written in place, with a warning. If that write fails, the old content is put back; only a
killed process can leave half a file then.

## Rollback on no-changes

If nothing from pyproject.toml was changed, it rolls back the changes to the `uv.lock` file.

So, only top-level dependencies changes trigger a `uv.lock` update.

## Upgrade `equal`/`pinned` dependencies

Honestly, I think it's insecure to upgrade pinned dependencies automatically.
Because they must be pinned for a reason.

For applications that require strict control of dependencies, maybe better to use `frozen` mode of `uv sync`.

But for someone it can be useful to upgrade pinned dependencies automatically.

And we can do it.

```shell
uv-upgrade --profile with_pinned
```

It handles only `equal` (`==`) and NOT `strictly equal` (`===`) operators.

So, even in this mode, it won't change `bla===2.0.0`.

Under the hood it:

- collect all top-level dependencies information
- changes `==` version constraints to `>=`
- runs the standard upgrade process by `uv`
- upgrade `pyproject.toml` files accordingly with returning `==` constraints back

Note: more `upgrade` profiles can be added later. Or/and custom verbose `features` options.

Note: Can be combined with `--interactive` mode.

## Interactive mode

You can run the tool in interactive mode.

You must `Accept` or `Reject` each proposed change.

```shell
uv-upgrade --interactive
```

Demo example:

![Interactive mode in a terminal: for each dependency (file, group, old and new constraint, such as typer >=0.19.0 to >=0.20.1) an Accept or Reject menu](images/demo_interactive.png)

## Get special cases

This allows you to see all the top-level dependencies that have some special constraints.
Like:

- ranges (`bla>=1.0.0,<2.0.0`)
- not defined bounds (`bla`)
- equal/pinned dependencies (`bla==2.0.0`)
- unhandled constraints (`bla<1.0.0`)

```shell
uv-upx helpers collect-top-level-dependencies-from-project --only-special-cases
```

## Why?

I needed this for my own projects.

I know these issues:

- [Upgrade dependencies in pyproject.toml (uv upgrade)](https://github.com/astral-sh/uv/issues/6692)
- [What is the intended workflow for updating dependencies with uv?](https://github.com/astral-sh/uv/issues/6794)

But I didn't see enough progress.

So, I implemented this tool for my own usage.

Maybe it will be useful for someone else.

## Why not in Rust?

It is being ported: the Rust implementation lives in `rust/uv_upx` (same commands, flags and results; the parity
tests check it against the Python one) and will replace the Python package on PyPI after the switch-over described
in [rust_rework.md](rust_rework.md). Until then PyPI ships the Python version.
