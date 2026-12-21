# PyRexia

> *Pyrexia* (noun): the medical term for fever. Conveniently, it starts with "Py".

PyRexia is a self-hosted health log for your household. It tracks who is sick,
how their fever develops and which medicine they were given, so nobody has to
ask "when did they last get something?" at 3 a.m.

> [!NOTE]
> PyRexia is in the design phase. The documentation describes the intended
> first version; there is no runnable release yet.

## Features

Planned for the first version:

**Log**

- See when each person last took medicine, what it was and how much
- Record medicine doses and temperature readings
- Record when an illness starts and ends

**Look back**

- Fever curve per person, with medicine doses marked on it
- Calendar of who was sick when
- Sick days per person
- Temperature readings and medicine doses per person and day

## Quick start

Once the first release is published:

```bash
docker run -d --name pyrexia -p 8000:8000 -v pyrexia-data:/data ghcr.io/fgierlinger/pyrexia:latest
```

Then open <http://localhost:8000>. See [Setup](docs/setup.md) for Docker
Compose, configuration and backups.

> [!WARNING]
> PyRexia has no built-in login and stores health data. Do not expose it
> directly to the internet.

## Documentation

- [Architecture](docs/architecture.md): components, data model and design decisions
- [Setup](docs/setup.md): installation, configuration, development and releases

## Contributing

Commits follow [Conventional Commits](https://www.conventionalcommits.org/).
Versions and the changelog are generated from them with
[Commitizen](https://commitizen-tools.github.io/commitizen/). See
[Development](docs/setup.md#development) to get started.

## Medical disclaimer

PyRexia is a logbook, not a medical device. It does not check doses, intervals
or interactions. Follow the package leaflet and ask a doctor or pharmacist when
in doubt.

## License

[MIT](LICENSE)
