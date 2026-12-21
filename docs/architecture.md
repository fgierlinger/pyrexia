# Architecture

[← Back to README](../README.md)

This document describes the intended design of the first version.

## Overview

PyRexia is a single Python web application in a single container. It renders
its own pages and stores everything in one SQLite file on a mounted volume.

```mermaid
flowchart LR
    Browser["Browser (phone or desktop)"] -->|HTTP| Web

    subgraph Container
        Web["Web layer<br/>FastAPI, Jinja2, HTMX"] --> Services["Services<br/>logging and statistics"]
        Services --> Data["Data access<br/>SQLAlchemy"]
    end

    Data --> DB[("SQLite<br/>/data/pyrexia.db")]
```

## Technology

| Concern | Choice | Reason |
| --- | --- | --- |
| Language | Python 3.13 | Small codebase, good fit for data handling |
| Web framework | FastAPI | Input validation and API documentation included |
| User interface | Jinja2 and HTMX | Interactive pages without a separate frontend build |
| Charts | Chart.js | Handles the fever curve; served locally, no CDN |
| Database | SQLite | No second container, and a backup is one file |
| Data access | SQLAlchemy and Alembic | Typed models and versioned schema migrations |
| Packaging | Docker, multi-stage build | Small image that runs as a non-root user |

## Data model

```mermaid
erDiagram
    PERSON ||--o{ ILLNESS : has
    PERSON ||--o{ TEMPERATURE : has
    PERSON ||--o{ DOSE : takes
    MEDICINE ||--o{ DOSE : "given as"

    PERSON {
        int id PK
        string name
        bool active
    }
    ILLNESS {
        int id PK
        int person_id FK
        date started_on
        date ended_on "empty while ongoing"
        string note
    }
    TEMPERATURE {
        int id PK
        int person_id FK
        datetime measured_at
        decimal celsius
    }
    MEDICINE {
        int id PK
        string name
        string default_unit "ml, mg, tablet"
        bool active
    }
    DOSE {
        int id PK
        int person_id FK
        int medicine_id FK
        datetime given_at
        decimal amount
        string unit
    }
```

Temperatures and doses belong to a person, not to an illness. A reading can
therefore be logged first, before anyone decides whether it is an illness.
People and medicines are deactivated rather than deleted, which keeps the
history intact.

## Statistics

Statistics are calculated from the logged entries on request. Nothing is stored
twice, so correcting an entry also corrects every figure.

| Figure | Definition |
| --- | --- |
| Last medicine | Most recent dose per person |
| Sick day | Calendar day covered by at least one illness, including its first and last day |
| Ongoing illness | Counts up to and including today |
| Doses per day | Number of doses per person and calendar day |
| Readings per day | Number of temperature readings per person and calendar day |

Overlapping illnesses of one person count each day only once.

## Design decisions

- **Illnesses are recorded explicitly.** They are not derived from fever, since
  many illnesses come without one.
- **Timestamps are stored in UTC.** They are grouped into days using the
  configured time zone, so a dose at 00:30 counts towards the right day.
- **Temperatures are stored in Celsius.** Other units are a display concern.
- **No built-in login.** Access control is left to a reverse proxy or private
  network. Anyone who can reach the application can read and change all data.
- **No outbound connections.** Health data never leaves the container, and all
  assets are served locally.
- **No dosage advice.** The application shows what was given and when, but never
  whether another dose is safe.

## Planned repository layout

```text
.
├── src/pyrexia/
│   ├── main.py          # Application entry point
│   ├── config.py        # Environment configuration
│   ├── models.py        # Database models
│   ├── routes/          # Pages and form handling
│   ├── services/        # Logging and statistics
│   ├── templates/       # Jinja2 templates
│   └── static/          # CSS, HTMX, Chart.js
├── migrations/          # Alembic migrations
├── tests/
├── docs/
├── Dockerfile
├── compose.yaml
├── pyproject.toml
└── .cz.yaml
```
