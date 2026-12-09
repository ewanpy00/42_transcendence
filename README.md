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
scripts/    local setup and helper scripts
```

## First start

Requirements: Docker with Docker Compose, Make and OpenSSL 1.1.1 or later.
Docker must be running; local ports 443 and 8080 must be available.
Run all commands from the repository root.

1. Prepare local configuration and secrets:

```bash
make setup
```

This creates `.env` from `.env.example`, a PostgreSQL password and a self-signed
TLS certificate for `localhost`. Existing configuration and password files are
preserved. The TLS pair is recreated if either file is missing or empty.

2. Edit `.env` and set:

```dotenv
POSTGRES_DB=transcendence
POSTGRES_USER=transcendence
FRONTEND_URL=https://localhost
```

`SECRET_KEY` signs login tokens; the backend does not start without it.
Generate a key and paste the result into `SECRET_KEY` in `.env`:

```bash
openssl rand -hex 32
```

Keep an existing `SECRET_KEY`; do not regenerate it on every start.
Never commit `.env` or `secrets/`. Changing the PostgreSQL password file after
database initialization does not change the password stored in the database.

Continue with [Quick start](#quick-start) once the configuration is ready.

## Quick start

For an already configured project, run from the repository root:

```bash
make up
make ps
```

Wait until all five services report `healthy`, then open:

- Website: https://localhost
- API health: https://localhost/api/v1/health
- API documentation: https://localhost/api/docs

HTTP requests to `http://localhost:8080` redirect to HTTPS (except the nginx health probe).
`make up` runs setup again before building and starting containers.

The certificate is self-signed, so browsers display a trust warning until it is
trusted on that computer. Only import `secrets/nginx/localhost.crt`, never the private
key. WebSocket clients may also require certificate trust to connect over WSS.

Check HTTPS from the terminal without changing system trust:

```bash
curl --cacert secrets/nginx/localhost.crt https://localhost/api/v1/health
```

View logs with `make logs` (Ctrl+C exits the log viewer). Stop the services with
`make down`; database volumes are preserved. Do not use `docker compose down -v`
unless you intend to delete the project volumes and their data.

## Docs

- [docs/ISSUES.md](docs/ISSUES.md) - tasks per developer
- [CONTRIBUTING.md](CONTRIBUTING.md) - branches, PRs, folder ownership
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) - architecture and module map
- [docs/DEVOPS.md](docs/DEVOPS.md) - Docker services, configuration and secrets
- [docs/OAUTH.md](docs/OAUTH.md) - OAuth login flow and provider setup
