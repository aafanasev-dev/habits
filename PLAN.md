# Habits Tracker — Implementation Plan

Source: `idea.md`. This plan turns that idea into a buildable project, with the decisions made along the way written down.

## 1. Scope summary

- Users sign in with Google.
- A user creates **habits**: name, description, pictogram, optional level.
- A user defines **levels**, each with its own glow color (or no glow).
- A user places habits on **calendar days** (entries).
- Entry display states:
  | State | When | Pictogram | Glow |
  |---|---|---|---|
  | `planned` | day is in the future | grayscale | none |
  | `pending` | day is today or past, not yet approved | grayscale | level color (if the level has one) |
  | `done` | user approved it | full color | level color (if the level has one) |
  | `missed` (optional) | user explicitly marked "didn't happen" | grayscale, dimmed or crossed out | none |
- Users can also log an entry on today or a past day without planning it first, e.g. "drank alcohol today". It is created already approved.
- A built-in pictogram set of simple geometric shapes in several colors.
- SQLite now, PostgreSQL later, with no code changes beyond `DATABASE_URL`.
- Python backend, one Docker container, and a `run.sh` that builds the image, runs the container, and stops it when the script stops.

## 2. Tech stack

| Concern | Choice | Why |
|---|---|---|
| Web framework | **FastAPI** + Uvicorn | async, simple, built-in OpenAPI docs |
| ORM | **SQLAlchemy 2.x** | the same models work on SQLite and Postgres |
| Migrations | **Alembic** | needed for the later move to Postgres |
| Auth | **Authlib** (Google OIDC) + signed session cookie (`itsdangerous`, via Starlette `SessionMiddleware`) | standard OAuth2/OIDC flow, no JWT setup needed |
| Settings | `pydantic-settings` reading env vars / `.env` | |
| Frontend | Server-rendered **Jinja2** pages + small vanilla JS (or **HTMX**) for calendar interactions | no separate frontend build, which keeps the app in one container |
| Pictograms | Inline **SVG** generated from (shape, color); grayscale and glow done in CSS (`filter: grayscale(1)`, `filter: drop-shadow(...)`) | one source of truth, no image files |
| Tests | `pytest`, `httpx` TestClient | |
| Packaging | `pyproject.toml` (uv or pip) | |

## 3. Project layout

```
habits/
├── app/
│   ├── main.py              # FastAPI app factory, middleware, routers
│   ├── config.py            # Settings (DATABASE_URL, GOOGLE_*, SECRET_KEY, BASE_URL)
│   ├── db.py                # engine, SessionLocal, Base
│   ├── models.py            # User, Level, Habit, Entry
│   ├── schemas.py           # Pydantic request/response models
│   ├── auth.py              # Google OAuth routes + current_user dependency
│   ├── pictograms.py        # shape/color catalogue + SVG rendering
│   ├── routers/
│   │   ├── habits.py
│   │   ├── levels.py
│   │   ├── entries.py
│   │   └── pages.py         # HTML pages
│   ├── templates/           # base.html, login.html, calendar.html, habits.html, levels.html
│   └── static/              # app.css, calendar.js
├── migrations/              # Alembic
├── tests/
├── docs/google-oauth-setup.md
├── Dockerfile
├── .dockerignore
├── run.sh
├── .env.example
├── pyproject.toml
└── README.md
```

## 4. Data model

```
User
  id            PK
  google_sub    unique, not null      # stable Google account id
  email
  name
  avatar_url
  created_at

Level
  id            PK
  user_id       FK → User
  name          e.g. "light", "medium", "heavy"
  glow_color    nullable hex "#RRGGBB"; NULL = no glow
  sort_order

Habit
  id            PK
  user_id       FK → User
  name          not null
  description   text
  pictogram     string key, e.g. "circle:red"
  level_id      FK → Level, nullable
  archived      bool (soft delete, keeps history)
  created_at

Entry
  id            PK
  user_id       FK → User
  habit_id      FK → Habit
  date          DATE (user-local calendar day)
  status        enum: planned | done | missed
  approved_at   nullable timestamp
  note          text, nullable
  UNIQUE(habit_id, date)
```

- `pending` is not stored. It is computed as `status == planned AND date <= today`, so no background job has to flip states at midnight.
- "Today" depends on the user's timezone. Store `User.timezone` (sent by the browser on login), or have the client send its local date. Start with the client-sent date.
- Rules for Postgres portability: use `sa.Date` and `sa.DateTime(timezone=True)`, use a string column with a check constraint for the enum, and avoid SQLite-only SQL.

## 5. Pictogram set

- Shapes: circle, square, triangle, diamond, star, hexagon, heart, cross, ring, half-moon (about 10).
- Colors: red, orange, yellow, green, teal, blue, purple, pink, brown, gray (about 10).
- That gives about 100 pictograms, keyed `"<shape>:<color>"`. `pictograms.py` holds the SVG path for each shape and fills it with the color.
- Rendering: one `<svg class="picto">`, with CSS classes per state:
  - `.planned`, `.pending`, `.missed` → `filter: grayscale(1)`
  - `.glow` → `filter: drop-shadow(0 0 6px var(--glow))`, with `--glow` set inline from the level color
- The habit form shows the pictogram picker as a grid.

## 6. API / routes

Auth:
- `GET /login` → login page with a "Sign in with Google" button
- `GET /auth/google` → redirect to Google
- `GET /auth/google/callback` → exchange the code, upsert the User, set the session, redirect to `/`
- `POST /logout`

Pages (HTML):
- `GET /` → month calendar (default: current month; `?month=2026-11`)
- `GET /habits`, `GET /levels` → management pages

JSON API (used by the page JS; every route is scoped to the current user):
- `GET/POST /api/levels`, `PATCH/DELETE /api/levels/{id}`
- `GET/POST /api/habits`, `PATCH/DELETE /api/habits/{id}` (DELETE archives the habit)
- `GET /api/pictograms` → the catalogue
- `GET /api/entries?from=YYYY-MM-DD&to=YYYY-MM-DD`
- `POST /api/entries` `{habit_id, date, status?}`. A future date forces `planned`. Today or a past date may be created directly as `done`.
- `POST /api/entries/{id}/approve` → `done`. Rejected for future dates.
- `POST /api/entries/{id}/miss` → `missed`
- `DELETE /api/entries/{id}`

Ownership is checked on every query: always filter by `user_id = current_user.id`.

## 7. UI

- **Calendar page**: month grid. Each day cell shows its entries' pictograms in the correct state. Clicking a day opens a small panel with:
  - a list of habits to add (planned or done, depending on the date)
  - an Approve / Missed / Remove button for each existing entry
- A "Needs approval" strip lists all `pending` entries (past days not yet approved), so they don't get lost.
- **Habits page**: CRUD form with the pictogram picker and a level dropdown.
- **Levels page**: CRUD with a color picker and a "no glow" checkbox.
- Responsive, and usable on a phone. The phone is the main daily check-in device.

## 8. Google OAuth setup instructions (deliverable: `docs/google-oauth-setup.md`)

Contents:
1. Google Cloud Console → create a project, for example "habits".
2. APIs & Services → **OAuth consent screen** → External. Set the app name and support email, add scopes `openid`, `email`, `profile`, and add yourself as a test user while in Testing mode.
3. APIs & Services → **Credentials** → Create credentials → **OAuth client ID** → type *Web application*.
4. **Authorized JavaScript origins**:
   - `http://localhost:8000`
   - `https://habits.cloudopen.space`
5. **Authorized redirect URIs**:
   - `http://localhost:8000/auth/google/callback`
   - `https://habits.cloudopen.space/auth/google/callback`
6. Copy the Client ID and Secret into `.env` (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`).
7. Notes:
   - Google allows plain `http` only for `localhost`. The production domain needs HTTPS, so the container must sit behind a TLS-terminating reverse proxy (Caddy, nginx, or Traefik).
   - Behind the proxy, run Uvicorn with `--proxy-headers --forwarded-allow-ips="*"` so the generated callback URL uses `https`. Alternatively, set `BASE_URL` and build the redirect URI from it explicitly. This plan does both.
   - Publish the consent screen (move it out of Testing) before other people use the app.
   - Optional: set `ALLOWED_EMAILS` to restrict who can sign in.

## 9. Configuration (`.env.example`)

```
BASE_URL=http://localhost:8000
SECRET_KEY=change-me                      # session cookie signing
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
DATABASE_URL=sqlite:////data/habits.db    # later: postgresql+psycopg://user:pass@host/db
ALLOWED_EMAILS=                           # optional, comma-separated
```

## 10. Docker and run.sh

**Dockerfile** (single stage is enough):
- `FROM python:3.12-slim`
- install dependencies from `pyproject.toml`, copy `app/` and `migrations/`
- create a non-root user and `VOLUME /data` (the SQLite file lives there)
- `EXPOSE 8000`
- entrypoint: `alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"`. `exec` makes Uvicorn PID 1, so it receives SIGTERM.

**run.sh**:
```bash
#!/usr/bin/env bash
set -euo pipefail
IMAGE=habits:latest
NAME=habits
PORT=${PORT:-8000}
cd "$(dirname "$0")"

docker build -t "$IMAGE" .
docker rm -f "$NAME" >/dev/null 2>&1 || true

cleanup() { echo "Stopping $NAME..."; docker stop "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT INT TERM

docker run --rm --name "$NAME" \
  -p "$PORT:8000" \
  --env-file .env \
  -v "$(pwd)/data:/data" \
  "$IMAGE" &
wait $!
```
- The container runs in the background of the script, and `wait` keeps the script alive. On Ctrl+C, SIGTERM, or normal exit, the `trap` stops the container, and `--rm` removes it.
- `./data` on the host keeps the SQLite DB across restarts.

## 11. SQLite → PostgreSQL path (later)

- Code uses only SQLAlchemy and Alembic. Switching means changing `DATABASE_URL` and adding the `psycopg[binary]` dependency.
- Data migration: a one-off script, or `pgloader`, that copies the tables.
- Remove the SQLite-specific `connect_args={"check_same_thread": False}` behind a check on the URL scheme.

## 12. Implementation milestones

1. **Skeleton**: `pyproject.toml`, FastAPI app, config, health route `/healthz`, Dockerfile, `run.sh`, `.env.example`. *Done when* `./run.sh` serves `/healthz`, and Ctrl+C stops the container.
2. **Database**: SQLAlchemy models, Alembic initial migration, migrations run on container start.
3. **Auth**: Google OAuth via Authlib, session middleware, `current_user` dependency, login and logout pages, and `docs/google-oauth-setup.md`. *Done when* login works on localhost.
4. **Pictograms**: catalogue, SVG renderer, CSS states and glow, a picker component.
5. **Levels and Habits**: JSON API, management pages, tests for ownership isolation.
6. **Calendar and Entries**: month view, adding entries (planned or done), approve, miss, remove, the "Needs approval" strip, date-rule validation, and tests.
7. **Polish**: mobile layout, empty states, error pages, README.
8. **Deploy to habits.cloudopen.space**: reverse proxy with TLS in front of the container, production redirect URI checked, consent screen published.

## 13. Open questions (defaults assumed above)

1. **No level, or a level without a color**: no glow. The idea says pending entries have a "colored glow", but also that there may be no glow. *Default:* glow only when the habit's level has a color.
2. **Should a level belong to a habit or to an entry?** The idea puts it on the habit. A per-day intensity (e.g. "drank a lot today") might be more useful. *Default:* level on the habit. An optional per-entry level override could come later.
3. **Recurring plans** (e.g. "every Monday"): not in the idea. *Default:* out of scope for v1. Planning is one entry per day, with a "repeat for N days" helper as a possible extra.
4. **Missed state**: not in the idea. Included as optional so a past plan can be closed out honestly.
5. **Statistics and streaks**: out of scope for v1.
