# DevVault

A build-and-release platform for engineering teams: organizations (workspaces),
repositories, builds, signed releases, a per-repository dependency inventory, a dashboard,
and team management with invitations. Runs on synthetic data only.

| Layer | Technology |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic |
| Data | PostgreSQL 16, Redis 7 |
| Deploy | Docker Compose behind Nginx and the lab TLS gateway |

## Roles

| Role | Can |
|---|---|
| Viewer | read repositories, builds, releases and dependencies |
| Member (contributor) | + trigger builds and update build status |
| Manager (maintainer) | + create and edit repositories, cut releases, edit the dependency inventory, invite viewers and members, remove members and viewers |
| Owner | + change roles, invite managers, delete repositories, remove anyone (a workspace always keeps one owner) |

## Run the tests

```
cd backend
../.venv/Scripts/python.exe -m pytest -q
```

## Run with Docker

```
cp .env.example .env      # fill in every secret
make build up
docker compose -f deployment/compose.yaml --env-file .env run --rm backend \
    python -m app.cli seed-demo --passwords-out /data/demo-passwords.json
```

The demo data contains two organizations (Acme Platform and Northwind Labs) with staff,
repositories, a history of builds, releases and a dependency inventory. Account passwords
are generated at seed time and written only to the file given by `--passwords-out`.

## Documentation

- [docs/architecture.md](docs/architecture.md)
- [docs/security-model.md](docs/security-model.md)
- [docs/test-plan.md](docs/test-plan.md)
- [docs/operations.md](docs/operations.md)
