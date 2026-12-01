# TeamNotes: a note-taking REST service for small teams

A Flask + PostgreSQL REST API where users capture notes inside **teams**, with
**scoped role-based access control** (every permission is *resource × action × scope*),
**optimistic concurrency** so two people editing the same note can't silently overwrite
each other, and a **transactional audit log** of every change.
The repo also ships a Bootstrap web client at `/` for signing in, browsing and editing notes, and administering users and teams.

---

## Run it

### Docker (recommended: API + Postgres)
```bash
docker compose up --build
# API + UI on http://localhost:8000
```
On start the container runs `flask init-db`, which is idempotent. It creates the tables, syncs the role
grants, ensures the admin account and (with `SEED_DEMO=1`, the compose default) loads demo data.

| account | password | role | teams | sees |
|---|---|---|---|---|
| **admin@example.com** | **admin12345** | **admin (super user)** | all, globally | all 7 notes, users, teams, audit |
| lucas@example.com | password123 | member | Platform | 3 Platform notes |
| octavio@example.com | password123 | member | Platform, Analytics | 5 notes across both teams |
| maya@example.com | password123 | member | Analytics | 2 Analytics notes |
| sam@example.com | password123 | member | Design | 2 Design notes |
| vera@example.com | password123 | viewer | Analytics | 2 Analytics notes, read-only |

The login screen lists these accounts; click one to sign in as that user.
Example notes (`app/demo.py`) range from plain text, through rich documents (a runbook and meeting notes),
to interactive artifacts (a deploy checklist with a progress bar, a conversion calculator and a colour palette).
`tests/test_demo.py` asserts that each demo user sees exactly their own teams' notes.

Override `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD` via environment for anything real.

### Look at the database
The compose stack also starts **Adminer**, a web database browser, at **http://localhost:8080**:

| field | value |
|---|---|
| System | PostgreSQL |
| Server | `db` |
| Username / Password | `teamnotes` / `teamnotes` |
| Database | `teamnotes` |

Postgres is also published on `localhost:5432` (this machine only), so DBeaver, pgAdmin or `psql` can
connect with the same credentials, using `localhost` as the host. From a terminal:
```bash
docker compose exec db psql -U teamnotes      # then \dt to list tables, \d notes to describe one
```

### Local (no Docker)
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
export DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/teamnotes   # or sqlite:///teamnotes.db
export SECRET_KEY=$(python3 -c 'import secrets;print(secrets.token_hex(32))')
.venv/bin/flask --app wsgi init-db --demo
.venv/bin/flask --app wsgi run --port 8000
```

### Tests
```bash
.venv/bin/python -m pytest -q                       # in-memory SQLite, ~3 s
TEST_DATABASE_URL=postgresql+psycopg2://... .venv/bin/python -m pytest -q   # same suite on Postgres
```
48 tests: the demo data's scoping, auth, the per-role permission matrix, scope leakage (can an outsider see or touch
another team's data?), privilege escalation, version conflicts including a DB-level race, and
audit integrity. The suite passes on both SQLite and PostgreSQL 17.

### Try it with curl
```bash
TOKEN=$(curl -s localhost:8000/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"lucas@example.com","password":"password123"}' | jq -r .data.access_token)
curl -s localhost:8000/notes -H "Authorization: Bearer $TOKEN"
curl -s localhost:8000/notes -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"team_id":1,"title":"Runbook","content":"<h1>Deploy steps</h1>"}'
curl -s -X PATCH localhost:8000/notes/1 -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"content":"updated","version":1}'
```

---

## API

All endpoints except `POST /auth/login` and `GET /health` require `Authorization: Bearer <token>`.
Every response uses one of three envelopes, keyed by resource name:

```jsonc
// single object: GET /notes/1, POST /notes, PATCH /notes/1, ...
{ "data": { "note": { "id": 1, "team_id": 1, "title": "On-call runbook", "content": "...",
                      "version": 1, "created_by": 2, "updated_by": 2,
                      "created_at": "...", "updated_at": "..." } } }

// list: GET /notes?page=1&page_size=2
{ "data": { "notes": [ { ... }, { ... } ] },
  "metadata": { "page": 1, "page_size": 2, "pages": 3, "total_objects": 5 } }

// error: any 4xx/5xx
{ "error": { "code": "version_conflict", "message": "...", "details": { "current_version": 2 } } }
```

- Pagination: `page` starts at 1 (default 1), `page_size` is 1..100 (default 20). The server turns
  these into `LIMIT`/`OFFSET` in SQL. A page past the end returns an empty list with its metadata.
  Bad values return 422 with one entry per parameter in `details`.
- Keys: `user`/`users`, `team`/`teams`, `note`/`notes`, `members`, `membership`, `roles`, `audit_log`.
  `POST /auth/login` returns `data.access_token`, `data.token_type`, `data.expires_in`, `data.user`;
  `GET /auth/me` returns `data.user` and `data.permissions`.
- Clients branch on `error.code`. `message` is for people, `details` holds per-field specifics.

| Method | Path | Permission | Notes |
|---|---|---|---|
| POST | `/auth/login` | public | returns JWT + user |
| GET | `/auth/me` | any | current user + effective permissions |
| GET | `/users` · `/users/{id}` | users:read | scoped |
| POST | `/users` | users:create | admin provisions accounts (no self-signup) |
| PUT/PATCH | `/users/{id}` | users:update | changing `role` needs a **global** grant |
| DELETE | `/users/{id}` | users:delete | can't delete yourself |
| GET | `/teams` · `/teams/{id}` | teams:read | scoped |
| POST | `/teams` | teams:create | |
| PUT/PATCH | `/teams/{id}` | teams:update | |
| DELETE | `/teams/{id}` | teams:delete | 409 if the team still owns notes |
| GET | `/teams/{id}/members` | teams:read | |
| PUT/DELETE | `/teams/{id}/members/{user_id}` | teams:update | PUT is idempotent |
| GET | `/notes?team_id=&q=` | notes:read | scoped; `q` searches titles |
| POST | `/notes` | notes:create | `team_id` must be inside your scope |
| GET | `/notes/{id}` | notes:read | |
| PUT/PATCH | `/notes/{id}` | notes:update | **`version` required**; 409 on conflict |
| DELETE | `/notes/{id}` | notes:delete | |
| GET | `/roles` | any | the role policy, readable by every user |
| GET | `/audit?actor_id=&resource_type=&resource_id=` | audit:read | admin only |

`PATCH` = partial update. `PUT` = full replacement (all required fields must be sent).

Status codes: `201` created, `204` deleted, `400` malformed JSON, `401` no or invalid token,
`403` you lack the permission, `404` doesn't exist **or is outside your scope**,
`409` uniqueness or version conflict, `422` validation (all field errors reported at once).

---

## Data model

```
roles ──< permissions(resource, action, scope)        unique per (role, resource, action)
roles ──< users(name, email UNIQUE, password_hash)
users >──< teams            via team_memberships(user_id, team_id)
teams ──< notes(title, content, version, created_by, updated_by)   ON DELETE RESTRICT
users ──< audit_log(action, resource_type, resource_id, detail JSON)
```

### Roles (defined in `app/seed.py`, synced to the DB by `init-db`)

| role | users | teams | notes | audit |
|---|---|---|---|---|
| **admin** | CRUD · global | CRUD · global | CRUD · global | read · global |
| **member** | read, update · self | read · team | CRUD · team | – |
| **viewer** | read, update · self | read · team | read · team | – |

Scopes: **global** = any object. **team** = objects in a team you belong to (for users: you
plus teammates). **self** = yourself (users) or notes you created.

---

## Design choices I spent the most time on

### 1. Authorization as data: `resource × action × scope`
Rather than sprinkling `if user.is_admin` checks through handlers, every request answers two
questions in `app/authz.py`:

1. **`require(user, resource, action)` → scope.** Does the role grant this at all? If not, **403**.
2. **`in_scope(user, resource, scope, obj)`.** Does this object fall inside that scope?
   List endpoints use `scope_filter()`, the same rule expressed as a SQL predicate, so
   filtering happens in the database, so every page is full and `total_objects` is exact.

Consequences I chose on purpose:
- **Out-of-scope reads return 404.** To someone outside its scope, note 42 looks exactly like a
  note that doesn't exist.
- **Writes are checked against the *resulting* object**, so creating a note in, or moving a note
  into, a team outside your scope is refused. This uses the same `in_scope` function as reads.
- **Changing a role requires a *global* `users:update` grant.** "Edit self" must not mean
  "make myself admin". This is tested.
- **Roles live in code and are synced to the DB.** Policy changes are reviewed in PRs and versioned,
  while the DB stays the runtime source of truth that `/roles` and `/auth/me` expose.
- Tokens carry only the user id. The user and role are re-loaded per request, so revoking
  access (delete the user, change the role, remove from a team) takes effect immediately
  instead of when a JWT expires.

### 2. Concurrent editing: optimistic concurrency
"Several people working on the same note" has two failure modes: **lost updates** (my save
silently erases yours) and **lack of liveness** (I don't see your edits as you type). I solved the
first properly and deliberately deferred the second.

- Every note has a `version`. Updates **must** send the version they were based on.
  If it doesn't match, the API returns **409 `version_conflict`** with the current version and
  the client re-applies the edit. The frontend keeps your unsaved text when this happens.
- The check is enforced by the database write itself: SQLAlchemy's `version_id_col` makes it `UPDATE … WHERE id = :id AND version = :seen`.
  If a concurrent writer committed in between, zero rows match and that also becomes a 409.
  `test_db_level_race_is_caught` forces exactly that interleaving.

Live co-editing over WebSockets is the next step. Correct real-time collaboration needs OT or a CRDT
(e.g. Yjs/Automerge), presence and reconnection handling. That's a large, separate system.
Optimistic concurrency keeps every saved document consistent in the meantime, and a real-time
layer would keep using it for persistence (see "With more time").

### 3. Notes as HTML/CSS/JS "artifacts", stored safely
Note `content` is free-form text, including interactive HTML/JS, so teams can share small live
artifacts. That is stored XSS by design, so the safety boundary is explicit:
- **The API never renders content.** It stores and returns it as a JSON string only.
- **The frontend renders it in `<iframe sandbox="allow-scripts">` without `allow-same-origin`.**
  The artifact's scripts run in an opaque origin and cannot read the app's DOM, cookies,
  `sessionStorage` or bearer token. This was verified in headless Chrome: the artifact's script runs,
  and `parent.sessionStorage` throws `SecurityError`.
- Size is capped (1M characters per note, 2 MB per request).

### 4. One note, three ways to edit it
Interactive notes need code, but people mostly want to write text. The editor has three tabs:
- **Visual**: a normal rich-text editor (headings, bold/italic, lists, links, colour, undo) for
  non-programmers. The note is loaded into an iframe with `sandbox="allow-same-origin"` and **no**
  `allow-scripts`, so the page can edit it while nothing inside it (`<script>`, `onclick=`, `onerror=`)
  can execute. Text edits keep an interactive note's scripts intact. A note is only re-serialized if
  it was actually edited in Visual.
- **HTML**: the raw source, for building interactive notes.
- **Preview**: runs the note in the script-enabled sandbox described above.

Interactive notes open in Preview, others in Visual. Viewers get the same tabs, read-only.
This was verified in headless Chrome, including an `<img onerror=...>` probe that did not fire in Visual mode.
The toolbar uses `document.execCommand`. It is deprecated but still supported by every browser,
and it needs no build step. A real product would use ProseMirror/TipTap (see "With more time").

### Smaller choices
- **Audit rows are written in the same transaction as the change** they describe. A failed
  or rolled-back request leaves no audit entry, and a committed change always has one.
  Passwords are recorded as `password(redacted)`, never the value.
- **Deleting a team that still has notes returns 409** (FK `ON DELETE RESTRICT`). Silent cascade
  deletion of a team's notes is too destructive for an admin typo. Deleting a *user* keeps
  their notes (`created_by` → NULL), because notes belong to the team.
- **Login doesn't leak which emails exist.** Same response, and an equivalent hashing cost for
  unknown emails. Passwords are hashed with scrypt (werkzeug).
- **No self-signup.** For "several small teams", accounts are provisioned by an admin.
- **Validation is a small explicit helper** (`app/validation.py`) instead of a schema library. It rejects unknown
  fields and reports every field error at once.

---

## With more time

**Add**
- **Real-time co-editing:** WebSocket rooms per note (e.g. Flask-Sock or a small separate
  async service), a CRDT (Yjs) for merge, presence/cursors, and Postgres `LISTEN/NOTIFY` or Redis
  pub/sub to fan out across workers. The existing `version` would become the snapshot or compaction point.
- **A proper editor engine** (TipTap/ProseMirror) instead of `execCommand`, which is also what Yjs
  binds to for real-time co-editing.
- **Alembic migrations** instead of `create_all()`.
- **Custom roles and per-team roles** through the API (e.g. lucas is an editor in Platform but a viewer in
  Analytics). The `permissions` table already supports arbitrary grants. What's missing is a
  `team_memberships.role_id` and the admin endpoints.
- **Note sharing beyond the owning team** (`note_shares(note_id, team_id|user_id, level)`).
- Refresh tokens and revocation, login rate limiting, password reset.
- Note history/revisions (the audit log records *who* and *what fields*, not the old content).
- Full-text search (Postgres `tsvector`), cursor pagination, OpenAPI spec.

**Change**
- Move the frontend to its own repo or build, and serve the artifact iframe from a separate
  sandbox origin with a strict CSP (defence in depth on top of `sandbox`).
- Return `ETag`/`If-Match` for note versions (standard HTTP) in addition to the body field.

**Stop doing**
- Seeding a default admin password, even for demos. Require it via env and fail fast if it's missing.
- The JSON envelope for list responses could move to `Link` headers if clients prefer.

---

## Layout
```
app/
  __init__.py      app factory, auth hook, CLI (init-db)
  models.py        schema
  authz.py         scope resolution: require / in_scope / scope_filter
  auth.py          login, JWT, password hashing
  seed.py          role definitions, admin bootstrap
  demo.py          demo teams, users and example notes
  audit.py         transactional audit helper
  validation.py    request validation + pagination
  errors.py        uniform JSON errors
  api/             users, teams (+members), notes, roles, audit
static/index.html  Bootstrap client (demo login, Visual/HTML/Preview editor, admin)
tests/             pytest suite
```

---

## License
Copyright © 2026 Lucas Meyer. All rights reserved.

You may view, run and evaluate this code for personal, educational and assessment purposes.
**Commercial use is not permitted** without prior written permission from the author.

---

## Credits
Designed and built by **Lucas Meyer**, with Anthropic's Claude models used through Ollie Assistant.

Created for a 3-hour technical assessment that allowed the use of AI tooling.
