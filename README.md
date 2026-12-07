# Transcendence

A language-practice chat platform: a user (Teacher / Student) joins a queue, gets matched with a partner by filters (role, age, gender) and chats in real time (text, files, voice messages).

**Stack:** React (Vite, TypeScript) · FastAPI · SQLAlchemy + Alembic · PostgreSQL · WebSockets · Docker Compose · nginx

## Structure

```
backend/    FastAPI app (api, ws, services, models, alembic)
frontend/   React SPA (feature-based)
cli/        CLI built on the public API
deploy/     nginx, backups, monitoring
docs/       architecture, DB schema, API, issues
scripts/    helper scripts (issue generation, etc.)
```

## Quick start

Requirements: Docker with Docker Compose, Make and OpenSSL. Docker must be running.
Run all commands from the repository root.

1. On first setup, copy the configuration template:

```bash
cp .env.example .env
```

Set these values in `.env`:

```dotenv
POSTGRES_DB=transcendence
POSTGRES_USER=transcendence
SECRET_KEY=<output of: openssl rand -hex 32>
```

`SECRET_KEY` signs login tokens; the backend does not start without it.

2. Create the database password file **once**.

> If `secrets/postgres_password.txt` already exists, skip this step.
> Do not overwrite your existing password file.

```bash
mkdir -p secrets
chmod 700 secrets
(umask 077; openssl rand -hex 32 > secrets/postgres_password.txt)
```

Never commit `.env` or `secrets/`. Changing this file after database initialization
does not change the password stored in PostgreSQL.

3. Build and start the services:

```bash
make up
make ps
```

Wait until all five services report `healthy`, then open:

- Website: http://localhost:8080
- API health: http://localhost:8080/api/v1/health
- API documentation: http://localhost:8080/api/docs

The current local setup uses HTTP

View logs with `make logs` (Ctrl+C exits the log viewer). Stop the services with
`make down`; database volumes are preserved. Do not use `docker compose down -v`
unless you intend to delete the project volumes and their data.

## Docs

- [docs/ISSUES.md](docs/ISSUES.md) - tasks per developer
- [CONTRIBUTING.md](CONTRIBUTING.md) - branches, PRs, folder ownership
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) - architecture and module map
- [docs/DEVOPS.md](docs/DEVOPS.md) - Docker services, configuration and secrets
- [docs/OAUTH.md](docs/OAUTH.md) - OAuth login flow and provider setup
