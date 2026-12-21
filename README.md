# PyRexia

> *Pyrexia* (noun): the medical term for fever. Conveniently, it starts with "Py".

PyRexia is a self-hosted health log for your household. It tracks fever, the
medicine each person was given and who was sick when, so nobody has to ask
"when did they last get something?" at 3 a.m.

> [!NOTE]
> PyRexia is in early development. Logging and nightly backups work;
> statistics and the API are not available yet. The documentation describes the
> intended first version.

## Features

Planned for the first version:

**Log**

- See each person's latest temperature and the medicine given in the past
  24 hours on one screen, designed for phones
- Record temperature readings, medicine doses, notes and diagnoses
- Backdate, edit and delete entries
- Record who gave a dose
- Log and read data through an API, for example from phone shortcuts or home
  automation

**Look back**

- Fever curve per person, with medicine doses marked on it
- Readings and doses per person and day
- Sick days per person, as a number, over time and in a yearly calendar
- Episodes, which group sick days that are close together
- Temperature limits for yellow (subfebrile) and red (febrile) days, set in the app
- How often each medicine was needed: total doses, days with a dose, doses per
  month and the average gap

PyRexia shows facts only. It has no reminders and does not say when the next
dose is due.

## Quick start

Once the first release is published, follow [Setup](docs/setup.md) to run
PyRexia with Docker Compose and create the first user.

## Documentation

- [Architecture](docs/architecture.md): components, data model and design decisions
- [Setup](docs/setup.md): installation, configuration, users, API tokens and backups
- [Contributing](CONTRIBUTING.md): development, commits and releases
- [Glossary](CONTEXT.md): what terms such as "sick day" and "episode" mean here

## Medical disclaimer

PyRexia is a logbook, not a medical device. It does not check doses, intervals
or interactions. Follow the package leaflet and ask a doctor or pharmacist when
in doubt.

## License

[GNU Affero General Public License v3.0](LICENSE)
