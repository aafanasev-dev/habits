# Habits tracker

Plan recurring actions on a calendar and check whether you followed the plan.

- Create **habits** (name, description, pictogram, optional level).
- Define **levels**, each with its own glow color (or no glow).
- Put habits on calendar days:
  - **future** day → pictogram in black and white (`planned`)
  - day has come → black and white with a colored glow until you approve it (`waiting for approval`)
  - approved → full color (`done`), or mark it `missed`
- You can also log something on today or a past day directly, e.g. "drank alcohol today".

## Access: admin, allow-list and invites

- Admins are listed in `.env` as `ADMIN_EMAILS=a@gmail.com,b@gmail.com`. They can always sign in and see **Admin** in the menu.
- Everyone else must be on the **allow-list**. On the admin page an admin can:
  - **add an email** to the list
  - **generate an invite link** (`/invite/<code>`). The person who opens it signs in with Google, their email is added to the list, and the invite is marked *used*. A link works only once. Unused invites can be revoked. If the person is already on the list, the invite stays unused.
  - **ban** a user: they can still sign in and look, but every change (habits, levels, calendar) is refused
  - **remove** a user: deletes their account and all their data, and takes them off the list
- Admins cannot be banned or removed from the UI.

Stack: FastAPI, SQLAlchemy plus Alembic on PostgreSQL 17 (psycopg 3), Jinja2 templates with vanilla JS, and Google sign-in via Authlib.

## Quick start (Docker)

```bash
cp .env.example .env      # then fill in SECRET_KEY, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET
# set DATABASE_URL in .env to the PostgreSQL sni_url
./run.sh                  # builds the image and runs it on http://localhost:8000
```

Ctrl+C (or killing `run.sh`) stops the container. The data lives in PostgreSQL.
**There is only one database:** `run.sh` on your laptop uses the same database as production.
Set `PORT=8080 ./run.sh` to use another port (then also update `BASE_URL` and the Google client).

To set up Google sign-in, see [docs/google-oauth-setup.md](docs/google-oauth-setup.md).
To try the app before Google is configured, set `DEV_LOGIN=true` in `.env`. A "Dev sign-in" form then appears on the login page. **Never enable this in production.**

## Local development (without Docker)

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
export DEV_LOGIN=true            # uses DATABASE_URL, i.e. the real database
alembic upgrade head
uvicorn app.main:app --reload
pytest                           # tests use a temporary SQLite file
```

For a local throwaway database instead, point `DATABASE_URL` at SQLite:
`export DATABASE_URL=sqlite:///./data/habits.db` (then `mkdir -p data`).

Run the tests against PostgreSQL too (never point this at the real database: the tests drop all tables):

```bash
docker run -d --rm --name habits-testpg -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test \
  -e POSTGRES_DB=habits_test -p 127.0.0.1:55432:5432 postgres:17
TEST_DATABASE_URL=postgresql+psycopg://test:test@127.0.0.1:55432/habits_test pytest
docker stop habits-testpg
```

Schema change: edit `app/models.py`, then `alembic revision --autogenerate -m "..."` and `alembic upgrade head`.

## Layout

```
app/
  main.py         app factory, session middleware, routers
  config.py       settings from env / .env, PostgreSQL URL from DATABASE_URL
  db.py           engine + session
  models.py       User, Level, Habit, Entry
  auth.py         Google OAuth + dev login
  access.py       allow-list, invites, user removal
  routers/admin.py admin page + /api/admin
  pictograms.py   10 shapes x 10 colors, SVG rendering
  routers/api.py  JSON API (/api/...)
  routers/pages.py HTML pages
  templates/, static/
migrations/       Alembic
scripts/sqlite_to_postgres.py  one-off copy of an old SQLite database into PostgreSQL
tests/
```

## API

| Method | Path | |
|---|---|---|
| GET | `/api/pictograms` | catalogue |
| GET/POST | `/api/levels` | |
| PATCH/DELETE | `/api/levels/{id}` | delete detaches habits |
| GET/POST | `/api/habits` | `?include_archived=true` |
| PATCH/DELETE | `/api/habits/{id}` | delete = archive |
| GET | `/api/entries?from=YYYY-MM-DD&to=YYYY-MM-DD` | |
| POST | `/api/entries` | `{habit_id, date, status?}`; future dates may only be `planned` |
| POST | `/api/entries/{id}/approve` \| `miss` \| `reset` | |
| DELETE | `/api/entries/{id}` | |
| POST | `/api/admin/allowed` | admin: `{email}` |
| DELETE | `/api/admin/allowed/{email}` | admin: only emails without an account |
| POST | `/api/admin/users/{id}/ban` \| `unban` | admin |
| DELETE | `/api/admin/users/{id}` | admin: remove the user and all their data |
| GET/POST | `/api/admin/invites` | admin: POST `{note?}` returns `{code, url}` |
| DELETE | `/api/admin/invites/{id}` | admin: revoke an unused invite |

Write endpoints return 403 for banned users. Admin endpoints return 404 for non-admins.

Interactive docs: `/docs`. "Today" is computed in the browser's timezone, which the page sends in a `tz` cookie.

## Database

The app reads its PostgreSQL connection from the `DATABASE_URL` env var. Set it to the `sni_url` from the freeholdy postgresql plugin credentials, verbatim. In production it lives in the server-side env (`fhcli env-get/env-set habits`), so the Docker image holds no secrets.

- The server is reached in SNI mode: TLS from the first byte (`sslnegotiation=direct`, which needs libpq 17+; `psycopg[binary]` bundles it).
- The app rewrites `postgresql://` to `postgresql+psycopg://` and `sslrootcert=system` to certifi's CA bundle, because the bundled libpq cannot find the system store.
- A non-Postgres `DATABASE_URL` (e.g. `sqlite:///./data/habits.db`) is used as is.
- If `DATABASE_URL` is empty, the app falls back to `db-credentials.json` (git-ignored; format in `db-credentials.example.json`). That works only outside Docker, because the image does not include the file.
- The container runs `alembic upgrade head` on start.

To copy an old SQLite database (for example a freeholdy `/data` volume download) into PostgreSQL:

```bash
python scripts/sqlite_to_postgres.py path/to/habits.db   # add --force-truncate to replace existing data
```

It upgrades the schema, copies every table with the original ids, resets the id sequences, and checks the row counts and ids, all in one transaction.
