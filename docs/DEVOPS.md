# DevOps

## Contents

- [Docker](#docker)
  - [Services](#services)
  - [Startup order](#startup-order)
  - [Connections](#connections)
  - [Builds and storage](#builds-and-storage)
  - [Commands](#commands)
- [Environment and secrets](#environment-and-secrets)
- [CI](#ci)

## Docker

First-run configuration: [README](../README.md#quick-start).

### Services

| Service | Purpose | Internal address |
| --- | --- | --- |
| `nginx` | Entry point; routes requests to frontend and backend | `nginx:80` |
| `frontend` | React build served by its own nginx | `frontend:80` |
| `backend` | Python / FastAPI application | `backend:8000` |
| `postgres` | Persistent application database | `postgres:5432` |
| `redis` | Temporary state and event coordination for backend integration | `redis:6379` |

Only nginx is published to the host: **http://localhost:8080**.

### Startup order

1. PostgreSQL, Redis and frontend can start in parallel.
2. Backend starts after PostgreSQL and Redis are healthy.
3. nginx starts after backend and frontend are healthy.

All health checks run every 20 seconds. nginx checks the frontend through its
proxy; backend checks `/health`, without testing database connectivity.
An unhealthy status alone does not restart a container. All services use
`restart: unless-stopped` to restart after process exit.

### Connections

```mermaid
flowchart LR
    Browser[Browser: localhost:8080] --> N[nginx:80]
    N -->|/| F[frontend:80]
    N -->|/api/| B[backend:8000]
    B .-> P[postgres:5432]
    B .-> R[redis:6379]
```

Compose creates a shared default network. Services resolve each other by service
name. Backend connection settings are provided; application database/Redis
integration is implemented by the backend/database developers.

### Builds and storage

- Backend: Python image + dependencies + application code; runs as `appuser`.
- Frontend: Node.js builds React; the final image contains nginx and `dist/`, without Node.js.
- `postgres_data`: PostgreSQL data at `/var/lib/postgresql/data`.
- `redis_data`: Redis storage at `/data`; persistence behavior depends on Redis configuration.
- `secrets/postgres_password.txt`: password only, mounted into PostgreSQL and backend at `/run/secrets/postgres_password`.
- `deploy/nginx/default.conf`: host-mounted reverse proxy configuration, read-only.
- `frontend/nginx.conf`: configuration copied into the frontend image.

### Commands

Run from the repository root:

```sh
make up     # Build and start services
make ps     # Show service status
make logs   # Follow logs; Ctrl+C exits the viewer
make down   # Remove containers and network; keep named volumes
```

`docker compose down -v` deletes project volumes and their data.

API check: **http://localhost:8080/api/v1/health**.

API docs: **http://localhost:8080/api/docs**.

## Environment and secrets

| File | Purpose | Commit to Git |
| --- | --- | --- |
| `.env` | Local configuration used by Compose | No |
| `.env.example` | Configuration template without real secrets | Yes |
| `secrets/postgres_password.txt` | PostgreSQL password only, without `POSTGRES_PASSWORD=` | No |

- Compose mounts the password into PostgreSQL and backend at `/run/secrets/postgres_password`.
- `POSTGRES_PASSWORD_FILE` specifies this path. PostgreSQL reads it automatically; backend code must explicitly support reading the file.
- Root `.env` values reach containers only when passed through Compose, for example through `environment` or `env_file`.
- Local permissions: `700` for `secrets/`, `600` for the password file.
- Compose file-based secrets do not encrypt the source file on the host.
- Changing the password file does not update the password in an initialized PostgreSQL database.
- Never include real passwords, tokens or private keys in Git, images, logs or documentation.

First-run commands: [README](../README.md#quick-start).

## CI

Workflow: [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).
Runs when a pull request into `develop` or `main` is opened, reopened or updated
with new commits. A push without an open PR does not trigger this workflow.

| Job | Runtime | Checks |
| --- | --- | --- |
| Backend checks | Python 3.12 | Install `backend/requirements-dev.txt`, run Pytest and Ruff |
| Frontend checks | Node.js 24 | Run `npm ci`, ESLint and the production build |

- Jobs run independently on separate temporary Ubuntu runners provided by GitHub.
- A failed command fails its job. Results and logs appear in the PR checks and Actions tab.
- Ruff settings are stored in `backend/ruff.toml`; frontend commands are defined in `frontend/package.json`.
- CI checks code; it does not deploy the application or start the Compose stack.
- To block merges on failure, make both jobs required status checks in the GitHub rules for `develop` and `main`. The workflow alone does not enforce this.
