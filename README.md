# travel-app

A travel photo-sharing platform: upload trip photos, organize albums, and browse others' journeys. Later: posts and travel guides, then follows and feeds.

**Status:** M0 — infrastructure. See [`docs/roadmap.md`](docs/roadmap.md).

## Docs
- [Charter](docs/charter.md) — scope, phases, product standards
- [Architecture](docs/architecture.md) — stack, layering, directory layout, upload flow, operations
- [Security checklist](docs/security-checklist.md)
- [Roadmap](docs/roadmap.md)
- [Decisions (ADRs)](docs/decisions/README.md)
- [Workflow](docs/workflow.md)

## Names: `travelapp` vs. the brand
- **`travelapp`** is the internal code name. It is used for the Python package, the Docker Compose project, service names, buckets and database names. It does not change when the product gets its public name.
- **The brand name** (not chosen yet; Claude recommends deciding before M4 deployment, see ADR-0009) is what users see. It lives only in the `SITE_NAME` setting and in frontend copy, logo and legal pages. Code never hard-codes it.
- The GitHub repository stays `travel-app`.

See [ADR-0009](docs/decisions/0009-name-domain.md).

## Project layout
```
backend/      FastAPI API + Celery worker (one Python package: travelapp)
frontend/     Next.js web app
docs/         charter, architecture, roadmap, ADRs, security checklist
.env.example  every environment variable the services read, with local defaults
```
The full planned layout, and which roadmap item creates each part, is in [`docs/architecture.md`](docs/architecture.md) section 8.

## Getting started

### 1. Prerequisites
- **Git**
- **Docker** with Docker Compose v2 (`docker compose version` should work).
  - Windows: use WSL 2 and Docker Desktop with the WSL 2 backend; run every command below inside the WSL terminal.
  - macOS: Docker Desktop. Linux: Docker Engine + the Compose plugin.

For now nothing else is needed: PostgreSQL, Redis, the local object storage (SeaweedFS, ADR-0010) and the app itself run inside Docker. If a later M0 item (for example pre-commit hooks) needs a tool on your machine, it adds it here.

### 2. Get the code
```bash
git clone https://github.com/junhao-logan/travel-app.git
cd travel-app
```

### 3. Create your local config
```bash
cp .env.example .env
```
The defaults work for local development as-is. `.env` is ignored by git; never commit it.
For production, every password and secret must be regenerated (see the header of `.env.example`).

### 4. Start the services
```bash
docker compose up -d
```
This starts the local services defined in [`compose.yaml`](compose.yaml). The first run downloads the images and builds the backend image, which takes a few minutes; later starts take seconds.

| Service | What it is | From your machine |
|---|---|---|
| `postgres` | PostgreSQL 16 database | `127.0.0.1:5432` |
| `redis` | Redis 8.12 (login sessions, task queue); password required | `127.0.0.1:6379` |
| `s3` | SeaweedFS, an S3-compatible stand-in for Cloudflare R2 (ADR-0010); creates the `S3_BUCKET` bucket on first start | `http://127.0.0.1:8333` |
| `backend` | FastAPI API server; reloads automatically when code in `backend/src` changes | `http://127.0.0.1:8000` (API docs at `/docs`) |
| `worker` | Celery worker: runs background tasks (photo processing from M2) | (no port) |
| `beat` | Celery beat: puts scheduled tasks on the queue (cleanup jobs from M2) | (no port) |

Usernames and passwords are the ones in your `.env`. Ports are bound to `127.0.0.1`, so other devices on your network cannot reach them. Inside Docker, services reach each other by service name (`postgres`, `redis`, `s3`), which is what `.env` uses.

`backend`, `worker` and `beat` run the same image ([`backend/Dockerfile`](backend/Dockerfile)) with different commands. The frontend joins this stack in the M0 "frontend skeleton" item. After changing backend dependencies run `docker compose up -d --build`; after changing worker code run `docker compose restart worker beat`.

Everyday commands:
```bash
docker compose ps              # status; postgres, redis, s3 "healthy"; backend, worker, beat "running"
docker compose logs -f redis   # follow one service's logs
docker compose stop            # stop, keep data
docker compose down            # remove containers, keep data
docker compose down -v         # remove containers AND all local data (fresh start)
```

### 5. Check the stack (optional)
```bash
scripts/check-compose.sh
```
Starts a separate copy of the stack (project `travelapp-check`, so your own data is untouched), checks that every service is healthy, that ports are bound to `127.0.0.1`, that passwords are enforced and that data survives a restart, then removes the copy. Needs `bash` and `curl` 7.75 or newer. Stop your own stack first (`docker compose down`), because both use the same ports.
