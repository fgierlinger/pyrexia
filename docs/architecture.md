# Architecture

[← Back to README](../README.md)

This document describes the intended design of the first version. So far, login,
settings, the container and the workflows exist. Terms such as
*sick day* and *episode* are defined in the [glossary](../CONTEXT.md).

## Overview

PyRexia is a Django application in a single container. It serves its own pages
and an API, and stores everything in one SQLite database on a mounted volume.

```mermaid
flowchart LR
    Browser["Browser (phone first)"] -->|session login| Pages
    Client["Shortcut or automation"] -->|API token| API

    subgraph Container
        Pages["Pages<br/>Django templates, HTMX"] --> Services["Services<br/>logging and statistics"]
        API["API<br/>Django Ninja"] --> Services
        Scheduler["Scheduler"] --> Backup["Database snapshot"]
    end

    Services --> DB[("/data/db.sqlite3")]
    DB --> Backup
    Backup --> Snapshots[("/data/backups/")]
```

Pages and API use the same services, so both follow the same rules.

## Technology

| Concern | Choice | Reason |
| --- | --- | --- |
| Language | Python 3.13 | Good fit for a small web application |
| Web framework | Django 5.2 LTS | Login, sessions, form protection and migrations included |
| API | Django Ninja | Typed endpoints with generated documentation |
| User interface | Django templates and HTMX | Interactive pages without a separate frontend build |
| Charts | Chart.js | Handles the fever curve; served locally, no CDN |
| Database | SQLite | No second container, and a snapshot is one file |
| Web server | Gunicorn and WhiteNoise | Serves pages and static files from one container |

## Data model

```mermaid
erDiagram
    PERSON ||--o{ READING : has
    PERSON ||--o{ DOSE : receives
    PERSON ||--o{ NOTE : has
    PERSON ||--o{ DIAGNOSIS : has
    INGREDIENT |o--o{ MEDICINE : "is in"
    MEDICINE ||--o{ DOSE : "given as"
    USER ||--o{ DOSE : gives
    USER ||--o{ API_TOKEN : owns

    PERSON {
        string name
        bool hidden
    }
    READING {
        datetime measured_at
        decimal celsius
    }
    INGREDIENT {
        string name
    }
    MEDICINE {
        string name
        string unit "ml, tablet"
        bool hidden
    }
    DOSE {
        datetime given_at
        decimal amount "optional"
        string comment "optional"
    }
    NOTE {
        datetime noted_at
        string text
    }
    DIAGNOSIS {
        date diagnosed_on
        string name
    }
    USER {
        string username
        string password_hash
    }
    HOUSEHOLD_SETTINGS {
        decimal subfebrile_from "default 37.5"
        decimal febrile_from "default 38.0"
    }
    API_TOKEN {
        string name
        string token_hash
        bool can_write
    }
```

- A user logs in; a person is tracked. The two are not linked.
- "Given by" defaults to the user who logs the dose and can be changed.
- The amount of a new dose defaults to the last one for that person and medicine.
- The household settings are a single row that every user can change in the app.
- Persons and medicines that have entries can be hidden but not deleted, so old
  statistics stay correct.
- Entries can be edited and deleted by every user. There is no change history.

## First screen

One card per person shows the latest temperature and the last dose of each
active ingredient in the past 24 hours, with the time since then. Medicines
without an ingredient are listed by name. Each card has buttons to add a
reading, dose or note.

## Statistics

Statistics are calculated from the entries on request and never stored, so
correcting an entry or a threshold also corrects every figure.

| Figure | Definition |
| --- | --- |
| Subfebrile day | Highest reading of the day is at least the subfebrile limit but below the febrile limit; shown in yellow |
| Febrile day | Highest reading of the day is at least the febrile limit; shown in red |
| Sick day | A subfebrile or febrile day |
| Episode | Sick days with at most two days without one between them |
| Readings and doses per day | Count per person and calendar day |
| Medicine use | Per person and medicine: total doses, days with a dose, doses per month, average gap between days with a dose |

Days run from midnight to midnight in the configured time zone. Notes and
diagnoses appear in the calendar without a sick-day color.

## Users and API access

- Users log in with a username and password. They are created with the
  `createuser` command; there is no sign-up page.
- All users have the same rights.
- Logins last 180 days and are renewed with every visit.
- Each user creates and revokes their own API tokens. A token is read-only or
  read and write, and only its hash is stored.
- Doses logged through the API are given by the token's owner unless the
  request names another user.
- Users cannot be managed through the API.

## Backups

A scheduler process runs next to the web server in the same container. At 03:00
it writes a consistent copy of the database to `backups/` using SQLite's own
backup function, and keeps the newest 14. After downtime, it catches up once.
PyRexia shows a warning when the latest snapshot is more than two days old,
which also reveals a scheduler that has stopped.

## Design decisions

- **Only temperature makes a sick day.** Medicine is also given for recurring
  conditions without fever, which would otherwise count as sickness. The cost
  is that an illness without a raised temperature adds no sick days.
- **Episodes are calculated, not entered.** Nobody has to remember to start or
  end an illness.
- **Facts only.** PyRexia never suggests whether another dose is safe, because
  an unlogged dose would make that advice wrong.
- **Local login only.** This is enough for one household. Single sign-on can be
  added later through Django's authentication system.
- **No outbound connections.** Health data never leaves the server, and all
  assets are served locally.

## Not in the first version

Single sign-on, symptom lists, medicine schedules, reminders, export, offline
use, products with several active ingredients and languages other than English.

## Repository layout

```text
.
├── pyrexia/             # Django project
│   └── core/            # Models, pages, commands and static files
├── tests/
├── docs/
├── .github/
│   ├── rulesets/        # Branch rules for main
│   └── workflows/       # Checks, images and releases
├── manage.py
├── Dockerfile
├── docker-entrypoint.sh
├── compose.yaml
├── .env.example
└── pyproject.toml       # Dependencies and Commitizen configuration
```
