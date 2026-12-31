# Contributing

## Ground rule: check the function index first

Before writing a new function, read [`docs/functions.md`](docs/functions.md).
If something there already does the job, call it. A second implementation of
an existing thing creates the bug that fires the next time someone fixes only
one copy.

If a second implementation is genuinely necessary, say so in its row and in a
comment on the function itself:

```python
# Deliberately not `existing_thing`, because <reason>. Do not add a third.
```

## Development setup

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

Run it locally without Docker:

```bash
export NXRAY_DATA_DIR=./data
export NXRAY_ADMIN_PASSWORD_HASH="$(echo 'devpassword' | .venv/bin/python -m app.hashpw | grep -oP '(?<=HASH=).*')"
.venv/bin/uvicorn app.main:app --reload --port 8080
```

Tests never need a switch: the NX-API client is tested against a mock
transport, and the parsers against output recorded from a real switch in
`tests/fixtures/`.

## Before opening a pull request

The same checks CI runs:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest
docker build -t nxray:dev .
```

## Conventions

**Pull requests target `dev`.** `main` only moves when a release is merged.

**Update the function index in the same commit.** A commit that adds,
renames, changes the signature of, or removes a public function and does not
touch `docs/functions.md` is incomplete. `tests/test_function_index.py` fails
the build when a function has no row, or a row names a function that is gone.

**Update the CHANGELOG in the same pass.** Every user-facing change gets an
entry under `## [Unreleased]`, in the right subsection, newest first.
Repository plumbing (CI config, issue templates, editor settings) gets no
entry.

**Documentation ships with the code**, not after it.

**One place for each setting.** `app/config.py` is the only module that reads
`os.environ`, and every setting it reads is described in `nxray.env.example`
and `docs/configuration.md`.

**Migrations are append-only.** Add to the end of `_MIGRATIONS` in
`app/db.py`. Editing an applied migration leaves existing databases behind.

**Nothing changes the switch by accident.** Only `show` commands go through
`NxapiClient.show()`. Each configuration change has its own method
(`create_user`, `delete_user`, `save_config`) that builds its one command
from checked values; add a new method like them rather than a way to send
free text. Every form that changes something calls `require_csrf` first.

**Never commit real switch output unscrubbed.** Replace serial numbers,
hostnames, addresses, usernames and port descriptions before adding a fixture.

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`,
`docs:`, `test:`, `refactor:`, `chore:`.

## Branches

Work happens on `dev` and reaches `main` through a pull request. The changelog
version section is part of the branch the pull request carries.

## Releases

Nobody makes a release or a tag by hand.

- **Beta.** On GitHub: Actions, **Publish beta (dev channel)**, **Run workflow**, branch `dev`.
  The title is required and must be the exact tag, `v<version>-beta.<n>` (n is one
  above the last beta of that version); with any other title the run stops before it
  builds and says which one it wants. It pushes `:beta`, `:X.Y.Z-beta.N` and
  `:dev-<short sha>` to GHCR, then creates a GitHub pre-release whose notes are the
  `[Unreleased]` section of the changelog. Once a version is released, the run stops
  until the version in `pyproject.toml` is bumped.
- **Stable.** Set the version in `pyproject.toml` and `app/__init__.py`, and move `[Unreleased]` into a
  dated section on `dev`, then merge `dev` into `main`. GitHub makes a **draft**
  release `v<version>` with that section as its notes. Read it and publish it;
  publishing creates the tag, which builds, signs and publishes the image and the switch
  package. Without a dated section for the version, or when it is already tagged, no
  draft is made.
