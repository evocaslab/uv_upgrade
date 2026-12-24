---
id: D-261224-plain-version-output
status: accepted
date: 2026-12-24
reopen_when: the Rust binaries become what PyPI ships, or a bug report cannot be traced to a commit from its version
---

# `--version` prints the plain version, without the commit sha

## Context

The shared release practice wants a command-line tool to print `X.Y.Z (sha[-dirty])`. `uv-upx --version` prints `uv-upx X.Y.Z`. The package is installed from PyPI, and every release there is built from the tag `vX.Y.Z` (`just rel-check` fails when the tag differs from the version).

## Drivers

- a version in a bug report leads to one commit
- no extra build machinery
- the Python and the Rust implementations print the same

## Considered options

| Option                          | Fits the drivers                                               | Cost                                                              | Hard to undo | Evidence                                                              |
| ------------------------------- | -------------------------------------------------------------- | ----------------------------------------------------------------- | ------------ | --------------------------------------------------------------------- |
| **plain version** (chosen)      | releases: yes, through the tag; a source checkout: no          | none                                                              | no           | `justfile`, recipe `rel-check`                                        |
| stamp the sha at build time     | releases and checkouts: yes                                    | `uv_build` has no build hook (another backend), plus a `build.rs` | no           | [uv build backend](https://docs.astral.sh/uv/concepts/build-backend/) |
| read the sha when the tool runs | git installs: yes (`direct_url.json`); Rust: needs its own way | two mechanisms to keep equal                                      | no           | [PEP 610](https://peps.python.org/pep-0610/)                          |

## Decision

In the context of a small tool released only by tag, facing a practice that wants the commit in `--version`, we chose the plain version over a build stamp, to achieve no extra build machinery, accepting that a source checkout or a git install does not say which commit it is.

## Consequences

- Good: one version source, the same output from both implementations.
- Bad: for an unreleased build, ask for the commit separately.

## Confirmation

Review only: `uv-upx --version` shows the version of `pyproject.toml`.

## Sources

- [uv build backend](https://docs.astral.sh/uv/concepts/build-backend/)
- [PEP 610, direct URL origin of installed distributions](https://peps.python.org/pep-0610/)
