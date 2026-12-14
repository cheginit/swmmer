# Contributing

Thank you for your interest in contributing!

## Development Setup

1. Install [pixi](https://pixi.sh) and [gh](https://github.com/cli/cli#installation).
1. Clone the repository.
1. Set up the development environment:

```console
pixi install -e dev
pixi install -e typecheck
```

1. Install pre-commit hooks:

```console
pixi r pcupdate  # optionally bump hooks to latest versions first
pixi r lint      # installs hooks and runs them across the repo
```

## Commit Messages

This project uses
[Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/). All commit
messages **must** follow this format:

```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

### Types

| Type       | When to use                            | Changelog section |
| ---------- | -------------------------------------- | ----------------- |
| `feat`     | A new feature                          | Added             |
| `fix`      | A bug fix                              | Fixed             |
| `perf`     | A performance improvement              | Changed           |
| `refactor` | Code restructuring, no behavior change | Changed           |
| `revert`   | Reverting a previous commit            | Fixed             |
| `docs`     | Documentation only                     | _(skipped)_       |
| `test`     | Adding or updating tests               | _(skipped)_       |
| `chore`    | Maintenance, dependencies, tooling     | _(skipped)_       |
| `ci`       | CI/CD changes                          | _(skipped)_       |

### Breaking Changes

Append `!` after the type, or add `BREAKING CHANGE:` in the footer:

```
feat!: drop support for Python 3.11
```

```
feat: new API

BREAKING CHANGE: `old_function` has been removed.
```

### Examples

```
feat(io): add support for GeoParquet output
fix: handle missing CRS in raster inputs
chore: bump ruff to v0.15.5
docs: add example notebook for elevation grid
```

## Updating the SWMM Solver

The solver source is the `extern/Stormwater-Management-Model` submodule. It tracks the
`develop` branch of the
[cheginit fork](https://github.com/cheginit/Stormwater-Management-Model) of pyswmm's
solver, where solver fixes merge before each goes upstream as its own pull request. A
checkout whose submodule still fetches from pyswmm needs `git submodule sync` to reach
the fork. A fork change that can alter results gets an entry in `docs/solver.md` with a
link to its pull request.

pixi builds `swmmer` as a conda package with conda-forge's compilers and rebuilds the
solver when its sources change, so the next pixi command after a solver edit or a
submodule move runs the new solver. Only the changed sources recompile. On Windows,
conda-forge's compilers need a Visual Studio install with the C++ build tools.

```console
git submodule sync
git submodule update --init
pixi r -e test315 test
```

## Running Tests

```console
pixi r -e test315 test
```

## Type Checking

```console
pixi r typecheck
```

## Documentation

```console
pixi r docs-serve
```

## Managing the Changelog

The changelog is maintained by [git-cliff](https://git-cliff.org) and generated
automatically from conventional commit messages.

```console
pixi r changelog                   # preview unreleased changes
pixi r changelog-update v<version> # add them to CHANGELOG.md as that release
```

Earlier sections stay as written.

## Releasing

1. Merge the changelog section for the release into `main`.
1. Run the Release workflow on `main` from the Actions tab. It builds and smoketests
    every wheel and the sdist without publishing, so a runner that never starts shows
    up before a tag exists.
1. Once every job passes, `pixi r release v<version> [notes-file]` tags the `main`
    commit and pushes the tag, which publishes to PyPI and then creates the GitHub
    release.

## Submitting Changes

1. Fork the repository.
1. Create a feature branch.
1. Make your changes with tests.
1. Ensure all checks pass.
1. Submit a pull request.
