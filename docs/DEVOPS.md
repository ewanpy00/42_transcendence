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
- [HTTPS and WebSocket](#https-and-websocket)

## Docker

First-start configuration: [README](../README.md#first-start).

Quick-start configuration: [README](../README.md#quick-start).

### Services

| Service | Purpose | Internal address |
| --- | --- | --- |
| `nginx` | HTTPS entry point; HTTP redirects and health probe | `nginx:443`, `nginx:80` |
| `frontend` | React build served by its own nginx | `frontend:80` |
| `backend` | Python / FastAPI application | `backend:8000` |
| `postgres` | Persistent application database | `postgres:5432` |
| `redis` | Temporary state and event coordination for backend integration | `redis:6379` |

Only nginx is published to the host: **https://localhost** and **http://localhost:8080**.

### Startup order

1. PostgreSQL, Redis and frontend can start in parallel.
2. Backend starts after PostgreSQL and Redis are healthy.
3. nginx starts after backend and frontend are healthy.

All health checks run every 20 seconds. nginx checks the frontend through its
proxy at `/nginx-health` over internal HTTP; backend checks `/health`, without testing database connectivity.
An unhealthy status alone does not restart a container. All services use
`restart: unless-stopped` to restart after process exit.

### Connections

```mermaid
flowchart TD
    Browser[Browser] -->|HTTP localhost:8080| H[nginx:80]
    H -->|308: use https://localhost| Browser
    Browser -->|HTTPS / WSS localhost:443| N[nginx:443]
    N -->|HTTP /| F[frontend:80]
    N -->|HTTP /api/| B[backend:8000]
    N -->|WS /ws| B
    B .-> P[postgres:5432]
    B .-> R[redis:6379]
```

Both nginx nodes are ports of the same container. After the HTTP redirect, the
browser makes a new HTTPS request. TLS ends at nginx; internal traffic is unencrypted.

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
make setup  # Prepare local configuration, password and TLS files
make up     # Run setup, build and start services
make ps     # Show service status
make logs   # Follow logs; Ctrl+C exits the viewer
make down   # Remove containers and network; keep named volumes
```

`docker compose down -v` deletes project volumes and their data.

API check: **https://localhost/api/v1/health**.

API docs: **https://localhost/api/docs**.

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

First-run commands: [README](../README.md#first-start).

## CI

CI means Continuous Integration: automated checks before merging changes.
Workflow: [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).

| Job | Runtime | Checks |
| --- | --- | --- |
| Backend checks | Python 3.12 | Install `requirements-dev.txt`, run Pytest and Ruff |
| Frontend checks | Node.js 24 | Run `npm ci`, ESLint and the production build |

- Runs when a PR into `develop` or `main` is opened, reopened or updated with new commits.
- Jobs run independently on temporary GitHub-hosted Ubuntu runners.
- Ruff settings are stored in `backend/ruff.toml`; frontend commands are defined in `frontend/package.json`.
- Failed commands fail the job; results and logs appear in the PR and Actions tab.
- To block merges, the repository owner must configure both jobs as required status checks for `develop` and `main`.
- This workflow checks code; it does not deploy the application or start Docker Compose.

## HTTPS and WebSocket

- nginx terminates TLS on port 443; internal upstream connections use HTTP.
- HTTP on host port 8080 redirects to `https://localhost` with status 308. `/nginx-health` remains available over HTTP for container probes.
- `/` routes to frontend, `/api/` routes to backend, and exact path `/ws` forwards WebSocket upgrades to backend.
- WebSocket clients use `wss://localhost/ws`. Proxy read/send idle timeouts are 120 seconds; heartbeat traffic must prevent idle disconnects.
- TLS files: `secrets/nginx/localhost.crt` and `localhost.key`, mounted read-only at `/etc/nginx/certs`.
- `make setup` calls `scripts/first_start_setup.sh`. It creates missing `.env` and database password files and preserves existing ones. It generates a TLS pair if either file is missing or empty; a nonempty pair is preserved without checking expiry or validity.
- The certificate is self-signed for `localhost` and `127.0.0.1`, valid for 365 days. Browser trust must be configured separately; never import or share the private key.
- nginx WebSocket routing and the backend `/ws` implementation are present; end-to-end WSS verification is pending.

Verify HTTPS without changing system trust:

```sh
curl --cacert secrets/nginx/localhost.crt https://localhost/api/v1/health
```
