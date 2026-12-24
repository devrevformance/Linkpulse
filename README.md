# LinkPulse

A small full-stack URL shortener and click analytics dashboard. Built with React, TypeScript, FastAPI, PostgreSQL, Redis, MongoDB and Docker Compose.

## Start in minutes

Prerequisites: Docker Desktop (Windows/macOS) or Docker Engine with the Compose plugin (Linux). Docker must be running. The first build needs internet access to download images and dependencies.

1. Extract the archive and open the **LinkPulse** folder in VS Code.
2. In the VS Code terminal run:

   ```bash
   docker compose up --build -d
   docker compose ps
   ```

3. Open **http://localhost:8080**. Create an account with any valid-looking email and a password of at least eight characters. No email confirmation is needed for this local project.
4. Create a short link, copy it, and open it. Press **Refresh** on the dashboard to see the click appear.

The dashboard, API, and databases run in five containers. You do not need Python, Node, PostgreSQL, Redis or MongoDB installed on the host.

### Optional configuration

The default Compose configuration is for local development. To use your own settings, copy `.env.example` to `.env` (PowerShell: `Copy-Item .env.example .env`; Bash: `cp .env.example .env`) and change the password, JWT secret and port. Do this before first startup if you want to change the PostgreSQL password; changing it later doesn't reset a previously initialized database.

Only the Nginx web server port is exposed, bound to the host loopback interface. Do not make this development stack publicly accessible without hardening it. The short links point to your local machine, not a public domain.

- App: http://localhost:8080
- Swagger API docs: http://localhost:8080/docs
- Health endpoint: http://localhost:8080/api/health

## Features

- Create an account, sign in/out, JWT-authenticated private dashboard
- Generate random seven-character codes or select a custom alias
- Search, copy, visit and delete links
- Cache-aside redirects with 5-minute TTL
- Redis-based per-user link creation limit (20 per minute)
- Persistent click analytics: lifetime clicks, 7-day UTC chart, per-link clicks, recent browser events
- Health checks and database status
- Docker Compose networking and persistent database volumes
- Unit tests and end-to-end smoke test

## Architecture

```mermaid
flowchart TD
    UI[React + TypeScript dashboard] --> N[Nginx :8080]
    N --> API[FastAPI]
    API --> PG[(PostgreSQL)]
    API --> R[(Redis)]
    API --> M[(MongoDB)]
    PG --- P[Accounts + URL records]
    R --- C[Redirect mappings + rate limits]
    M --- E[Click event documents]
```

All five services communicate over Compose's private network. Nginx serves the compiled React frontend and proxies API/redirect requests to FastAPI.

### Why three databases?

| Component | Responsibility | Example |
|---|---|---|
| PostgreSQL | Relational source of truth: user accounts and links | Link belongs to a user; code is unique |
| Redis | Fast, expiring key-value data | `link:my-alias` and `rate:create:1` |
| MongoDB | Event documents with flexible metadata | `{code, link_id, owner_id, timestamp, browser}` |
| Docker Compose | Reproducible service setup | `docker compose up --build -d` |

### Redirect lifecycle

1. Visitor requests `GET /r/my-alias`.
2. FastAPI looks up the mapping in Redis. A **HIT** uses the cached URL, link ID and account ID directly (no SQL query).
3. On a **MISS**, FastAPI queries PostgreSQL and caches the result for 300 seconds.
4. FastAPI returns HTTP 302 with the target URL and an `X-Cache: HIT` or `MISS` header.
5. A background task records a click document in MongoDB. The dashboard groups events into statistics.

PostgreSQL stores account ownership and unique aliases. The Redis key is invalidated when a link is deleted. MongoDB events retain historical clicks after deletion; reusing a code doesn't mix the per-link counts because they are keyed by the SQL link ID.

## API

Pass the access token as `Authorization: Bearer <token>` to protected routes. Open Swagger at `/docs` to try the API. Click **Authorize** and paste the token returned from register/login.

| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | /api/health | Database connectivity | No |
| POST | /api/auth/register | Create account | No |
| POST | /api/auth/login | Sign in | No |
| GET | /api/me | Current account | Yes |
| POST | /api/links | Create a short link | Yes |
| GET | /api/links | List own links | Yes |
| DELETE | /api/links/{id} | Delete own link | Yes |
| GET | /api/analytics | Own click activity | Yes |
| GET | /r/{code} | Public redirect | No |

Create link body:

```json
{"url": "https://github.com", "alias": "github-demo"}
```

Omit `alias` or set it to `null` for a generated code. Custom aliases must contain 3–32 ASCII letters, digits, underscores, or hyphens. Only HTTP(S) targets are accepted.

## Explore the databases

After creating a link and opening it:

```bash
docker compose exec postgres psql -U linkpulse -d linkpulse
```

At the psql prompt:
```sql
SELECT id, email FROM users;
SELECT id, code, target_url, owner_id FROM links;
\q
```

Redis:
```bash
docker compose exec redis redis-cli GET link:github-demo
docker compose exec redis redis-cli TTL link:github-demo
docker compose exec redis redis-cli DEL link:github-demo
```

To observe cache misses and hits after clearing this key, run twice (on Windows PowerShell use `curl.exe`):
```bash
curl -i http://localhost:8080/r/github-demo
```
First request should return `X-Cache: MISS`, second `X-Cache: HIT`. Don't pass `-L` unless you want to follow the redirect.

MongoDB:
```bash
docker compose exec mongodb mongosh linkpulse
```
At the Mongo shell:
```javascript
db.clicks.find().sort({timestamp: -1}).limit(5)
db.clicks.countDocuments()
exit
```

## Testing

Core unit tests (password hashing, URL and alias validation, code generation, browser classification):

```bash
docker compose exec api python -m unittest discover -s tests -v
```

End-to-end smoke test, on a running stack:

```bash
docker compose exec api python -m tests.smoke_test
```

The smoke test creates isolated accounts, verifies protected routes and account ownership, generates a link, tests Redis cache HIT and MISS, confirms MongoDB records clicks, checks deletion and rate limiting. It does not follow external redirects. It leaves test accounts and historical events in the development database.

## Project structure

```text
LinkPulse/
├── compose.yaml
├── .env.example
├── .gitignore
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py          # FastAPI routes and JWT auth
│   │   ├── database.py      # SQLAlchemy and PostgreSQL models
│   │   ├── services.py      # Redis and MongoDB clients
│   │   ├── config.py        # Environment settings
│   │   └── core.py          # Validation and password hashing
│   └── tests/
│       ├── test_core.py
│       └── smoke_test.py
└── frontend/
    ├── Dockerfile           # React build + Nginx
    ├── nginx.conf
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── index.html
    └── src/
        ├── main.tsx
        ├── api.ts
        └── styles.css
```

## Docker commands

```bash
docker compose ps
docker compose logs -f api
docker compose stop
docker compose start
docker compose down
```

`docker compose down` removes containers/network but preserves PostgreSQL and MongoDB volumes. To **permanently erase all accounts, links and click history**, use `docker compose down -v`. Redis is intentionally ephemeral.

If port 8080 is busy, set `APP_PORT=8081` in `.env` and run `docker compose up -d --build`. If startup fails, use `docker compose logs postgres mongodb api web` to locate the service with the error.

## Scope and limitations

This is deliberately a small learning project, not a production URL shortening service. Passwords use salted PBKDF2-SHA256; access tokens expire after 12 hours. The browser stores the JWT in local storage for simplicity. Use HTTPS, stronger secrets, database authentication, hardened session storage, abuse controls and a proper migration strategy if deploying publicly. Rate limiting fails open during a Redis outage; cached redirects may remain valid until TTL if cache invalidation fails or races with a concurrent redirect. Analytics are best-effort: a database outage can cause unrecorded clicks. The app records browser family and timestamp, not IP addresses or full user agents. There is no email verification, password recovery, bot filtering, or pagination. Frontend dependencies are pinned at the direct-package level; generate a lockfile with npm after the first successful dependency install for fully reproducible installs.

## Validation status

The pure backend unit tests passed in the build environment and Python sources compiled. The Compose YAML was parsed. Docker and the required frontend/backend dependency installations were not available in that environment, so a real multi-container build, browser UI check, and the end-to-end smoke test still need to be run locally using the commands above.
