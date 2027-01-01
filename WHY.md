# Why uv-upx

`uv lock --upgrade` moves `uv.lock` forward and leaves the constraints in `pyproject.toml` behind. `uv-upx` writes the
locked versions back into every `pyproject.toml` of the project or workspace, and restores the files if the run fails.

## In plain words

Think of a software project like a recipe book that lists the minimum version of each ingredient it needs, while a
separate shopping receipt records the exact, newer versions that were actually tested and bought. Over time, the recipe
book's listed minimums fall behind what the project already uses in practice. `uv-upx` automatically updates those
listed dependency versions across a Python project's configuration files to match the newer versions already tested and
locked. This saves developers from making tedious, error-prone manual edits across multiple files.

## uv has `uv upgrade`: which one do you need?

They move different ends of a constraint. Compared with uv 0.13.17 and uv-upx 0.5.0 on the same project:

| `pyproject.toml`                   | after `uv upgrade`      | after `uv-upgrade`      |
| ---------------------------------- | ----------------------- | ----------------------- |
| `pydantic>=2.10.0`                 | unchanged               | `pydantic>=2.14.4`      |
| `tomlkit>=0.12.0,<0.13`            | `tomlkit>=0.12.0,<0.16` | `tomlkit>=0.12.5,<0.13` |
| `typer`                            | unchanged               | `typer>=0.30.1`         |
| `pytest>=8.0.0` in the `dev` group | unchanged               | `pytest>=9.2.0`         |

- To get past an upper limit, use `uv upgrade`: it is part of uv, and `uv-upgrade` never changes an upper limit.
- To raise the lower limits to what you lock and test, dependency groups and workspace members included, use
  `uv-upgrade`.
- To only refresh `uv.lock`, `uv lock --upgrade` is enough.

## When not to use it

- You publish a library and want wide minimum versions. Raising floors drops support for older versions.
- Refreshing `uv.lock` is enough: `uv lock --upgrade` does that.
- You want to hold back large jumps, upgrade chosen packages or groups only, or fail CI when a floor is stale.
  `uv-upx` has none of these; `uv-upsync` has all of them.
- You want pull requests on a schedule: use Renovate or Dependabot.

## Compared with

Checked on 2026-12-31.

| Alternative                                                                                                                             | Best at                                                                                                                                                                                     | Pick it instead when                                                                                                                                                                                 |
| --------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [uv-upsync](https://github.com/pivoshenko/uv-upsync)                                                                                    | `--max-bump`, `--check`, per-package and per-group selection, holding back only the upgrades that do not lock, a pre-commit hook and a GitHub Action; raises `>` and `~=` too; Python 3.10+ | You have one `pyproject.toml` with `>=` bounds. It edits one file per run, leaves `==` pins and unconstrained dependencies alone, and takes versions from the package index, then tries to lock them |
| [uv-bump](https://github.com/zundertj/uv-bump)                                                                                          | A very small tool that raises floors across a workspace, with no dependency but uv                                                                                                          | You want almost no options. It keeps `==` pins, has no rollback, JSON result or interactive mode, and edits by regular expression                                                                    |
| [`uv upgrade`](https://github.com/astral-sh/uv/blob/main/crates/uv-project-commands/src/upgrade.rs)                                     | Native to uv: rewrites the upper bounds and pins that block a newer version                                                                                                                 | You want that, not higher floors: it leaves `>=` as written. It is a hidden command and refuses workspaces with several members                                                                      |
| [Renovate](https://github.com/renovatebot/renovate)                                                                                     | Pull requests for many ecosystems, uv workspaces included; `rangeStrategy: bump` raises ranges                                                                                              | A bot should propose the upgrades                                                                                                                                                                    |
| [Dependabot](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference#versioning-strategy) | Built into GitHub; `versioning-strategy: increase` raises the minimum, for uv too                                                                                                           | A GitHub-hosted bot is enough                                                                                                                                                                        |

Doing it by hand with `uv add` works when one dependency changes.

`uv-upx` exists for one combination that none of these has: floors taken from what `uv` itself locked, across all
workspace members, optional `==` pin upgrades (`--profile with_pinned`), a floor for a dependency written without
one, accept or reject per change (`--interactive`), a `--json` result, and `uv.lock` and every `pyproject.toml`
restored on failure.

## What stays out

Resolving, the lock file and the environment belong to `uv`. `uv-upx` opens no pull requests, runs no tests and
handles uv projects only.

## Sources

Searched for: uv upgrade pyproject.toml constraints; bump dependency lower bounds uv workspace. Read on 2026-12-31:
the source of [uv-upsync 2.5.1](https://github.com/pivoshenko/uv-upsync/tree/v2.5.1) (released 2026-12-13) and
[uv-bump 0.6.0](https://github.com/zundertj/uv-bump/tree/0.6.0) (released 2026-07-18); uv's
[upgrade command](https://github.com/astral-sh/uv/blob/main/crates/uv-project-commands/src/upgrade.rs) and
[issue 6794](https://github.com/astral-sh/uv/issues/6794), still open; Renovate's
[pep621 manager](https://github.com/renovatebot/renovate/blob/main/lib/modules/manager/pep621/readme.md) and
[`rangeStrategy`](https://docs.renovatebot.com/configuration-options/#rangestrategy); Dependabot's
[options](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference#versioning-strategy).
Other tools may exist.
