# Setup

[← Back to README](../README.md)

> [!NOTE]
> This describes the intended setup. The image, package and release workflow do
> not exist yet.

## Installation

You need Docker with the Compose plugin. Create a `compose.yaml`:

```yaml
services:
  pyrexia:
    image: ghcr.io/fgierlinger/pyrexia:latest
    restart: unless-stopped
    ports:
      - "8000:8000"
    environment:
      TZ: Europe/Vienna
    volumes:
      - pyrexia-data:/data

volumes:
  pyrexia-data:
```

Start it and open <http://localhost:8000>:

```bash
docker compose up -d
```

PyRexia has no login. To reach it from outside your network, use a VPN or a
reverse proxy that handles HTTPS and authentication.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `TZ` | `UTC` | Time zone used for display and for grouping entries into days |
| `PYREXIA_DATABASE_PATH` | `/data/pyrexia.db` | Location of the SQLite file |
| `PYREXIA_LOG_LEVEL` | `info` | `debug`, `info`, `warning` or `error` |

## Backup

All data is in the `pyrexia-data` volume. Stop the container before copying it,
so the database file is consistent:

```bash
docker compose stop
docker compose cp pyrexia:/data ./pyrexia-backup
docker compose start
```

## Update

Back up first, then pull the new image. Database migrations run on startup.

```bash
docker compose pull
docker compose up -d
```

## Development

You need Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/fgierlinger/pyrexia.git
cd pyrexia
uv sync
uv run alembic upgrade head
uv run uvicorn pyrexia.main:app --reload
```

For development, set `PYREXIA_DATABASE_PATH` to a local file such as
`./pyrexia.db`. Run the tests with:

```bash
uv run pytest
```

### Commits

Commits follow [Conventional Commits](https://www.conventionalcommits.org/).
`uv run cz commit` guides you through writing one.

| Commit | Example | Release |
| --- | --- | --- |
| `fix:` | `fix: count overlapping illnesses once` | Patch |
| `feat:` | `feat: add fever curve` | Minor |
| `feat!:` or `BREAKING CHANGE:` footer | `feat!: rename database variable` | Major |
| `docs:`, `test:`, `ci:`, `chore:` | `docs: explain backups` | None |

While the version is below 1.0.0, breaking changes raise the minor version.

### Releases

Releases are created from the commit history by
[Commitizen](https://commitizen-tools.github.io/commitizen/). On every push to
`main`, the release workflow will:

1. Run the tests.
2. Run `cz bump`, which sets the version, updates `CHANGELOG.md` and creates a
   `v<version>` tag. Without releasable commits, the workflow stops here.
3. Publish a GitHub release with the changelog entry.
4. Push the image to `ghcr.io/fgierlinger/pyrexia`, tagged with the version and
   `latest`.

Commitizen is configured in `.cz.yaml`:

```yaml
---
commitizen:
  name: cz_conventional_commits
  tag_format: v$version
  version_scheme: semver2
  version_provider: pep621
  update_changelog_on_bump: true
  major_version_zero: true
```
