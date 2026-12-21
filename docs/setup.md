# Setup

[← Back to README](../README.md)

> [!NOTE]
> There is no release yet, so the `latest` image does not exist. API tokens are
> described as planned.

## Installation

You need Docker with the Compose plugin. Create a `compose.yaml`:

```yaml
services:
  pyrexia:
    image: ghcr.io/fgierlinger/pyrexia:latest
    restart: unless-stopped
    env_file: .env
    ports:
      - "8000:8000"
    volumes:
      - data:/data

volumes:
  data:
```

Create a `.env` file next to it, using the [configuration](#configuration)
below. Then start PyRexia and create the first user:

```bash
docker compose up -d
docker compose exec pyrexia python manage.py createuser alex
```

Open <http://localhost:8000> and log in. To reach PyRexia from other devices,
put it behind a reverse proxy that provides HTTPS. PyRexia stores health data,
so avoid exposing it directly to the internet.

### Image tags

| Tag | Content |
| --- | --- |
| `latest` | The newest release |
| `<version>`, such as `0.3.0` | A specific release |
| `main` | The newest merge, not yet released |
| `sha-<commit>` | A specific merge |

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `PYREXIA_SECRET_KEY` | none, required | Long random value that protects logins |
| `PYREXIA_ALLOWED_HOSTS` | `localhost` | Host names PyRexia is served under, separated by commas |
| `PYREXIA_CSRF_TRUSTED_ORIGINS` | empty | Full address behind a reverse proxy, such as `https://pyrexia.example.org` |
| `PYREXIA_TIME_ZONE` | `UTC` | Time zone for display, days and the nightly snapshot, such as `Europe/Vienna` |

If every address in `PYREXIA_CSRF_TRUSTED_ORIGINS` uses HTTPS, logging in works
only over HTTPS.

Generate a secret key with:

```bash
openssl rand -base64 48
```

## Persons and medicines

Add the members of your household under **Settings**. Medicines can be added
there or while logging a dose. Persons and medicines that have entries cannot be
deleted; hide them to stop offering them for logging.

## Temperature limits

Every user can change the limits under **Settings** in PyRexia. The defaults are
37.5 °C for subfebrile and 38.0 °C for febrile. A change also applies to days
already logged.

## API tokens

Create a token in your settings, choose whether it may write, and copy it; it
is shown only once. Send it with each request:

```text
Authorization: Bearer <token>
```

The endpoints are documented at `/api/docs`.

## Backup

PyRexia writes a snapshot to `backups/db-YYYY-MM-DD.sqlite3` in the data volume
every night at 03:00 and keeps the newest 14. If it was not running at that time,
it catches up at the next start, so a new installation has its first snapshot
right away. **Settings** shows the last one, and the first screen warns when there
is none from the past two days.

The snapshots are on the same disk as the database. Copy the volume to another
machine with your usual backup tool, at any time after 03:00.

## Restore

Restore from a snapshot, not from a copy of the live database, which may be
incomplete. Changes made after the snapshot are lost.

```bash
docker compose stop
docker compose run --rm --entrypoint sh pyrexia -c 'rm -f /data/db.sqlite3* && cp /data/backups/db-2027-01-15.sqlite3 /data/db.sqlite3'
docker compose start
```

## Update

Database migrations run on startup.

```bash
docker compose pull
docker compose up -d
```
