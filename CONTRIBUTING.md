# Contributing

[← Back to README](README.md)

## Development

You need Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
mkdir -p data
export PYREXIA_DEBUG=true
uv run python manage.py migrate
uv run python manage.py createuser alex
uv run python manage.py runserver
```

Run the checks with:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Use invented data in tests, issues and screenshots, never real health data.

## Branches and pull requests

Work on a branch named `<type>/<topic>`, such as `feat/fever-curve`, and open a
pull request. Pull requests are squash merged, so the title becomes the commit
message on `main`.

## Commit messages

Commits and pull request titles follow
[Conventional Commits](https://www.conventionalcommits.org/).

| Commit | Example | Version |
| --- | --- | --- |
| `fix:` | `fix: use the highest reading of the day` | Patch |
| `feat:` | `feat: add fever curve` | Minor |
| `feat!:` or `BREAKING CHANGE:` footer | `feat!: rename time zone variable` | Major |
| `docs:`, `test:`, `ci:`, `chore:` | `docs: explain restore` | None |

Below 1.0.0, breaking changes raise the minor version.

## Workflows

| Workflow | Trigger | Result |
| --- | --- | --- |
| Checks | Pull request | Checks the title, lint, tests, migrations and image build |
| Image | Merge to `main` | Image tagged `sha-<commit>` and `main` |
| Release | Started manually | New version, changelog, tag and GitHub release |
| Release image | Release published | Image tagged `<version>` and `latest` |

The release workflow runs [Commitizen](https://commitizen-tools.github.io/commitizen/),
which derives the version from the commits since the last release. It stops if
none of them warrants one. To start it, open **Actions > release** on GitHub and
select **Run workflow**, or run:

```bash
gh workflow run release.yml
```

The version commit is also pushed to `main`, so it gets a `sha-<commit>` image
too.

## Repository setup

For maintainers.

### Release app

A GitHub App pushes the version commit to `main` and publishes the release. It
needs the permission *Contents: read and write* and access to this repository.
Store its ID as the variable `RELEASE_APP_ID` and its private key as the secret
`RELEASE_APP_PRIVATE_KEY`.

### Protection of main

The rules are prepared in
[`.github/rulesets/main.json`](.github/rulesets/main.json) but not active,
because GitHub does not enforce them for this repository while it is private.
They require a pull request, passing checks and squash merges, and allow only
the release app to bypass them.

Once the repository is public, make sure that `actor_id` in the file is the ID
of the release app, then activate the rules:

```bash
gh api --method POST repos/fgierlinger/pyrexia/rulesets --input .github/rulesets/main.json
```
