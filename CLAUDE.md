# CLAUDE.md — CareerMatch

This file guides Claude Code (and any human contributor) working in this repository.
Read it fully before making changes. Keep it updated when decisions or status change.

---

## 1. Project overview

**CareerMatch** is a backend-first, AI-powered job and career recommendation engine, built as a
resume-worthy portfolio project for a future backend engineer.

- **Primary deliverable:** a well-tested, well-documented FastAPI backend.
- **Secondary deliverable:** a polished React frontend that demonstrates the backend.
- **Hard constraint:** no paid APIs or services. All core features must work offline, without an
  external LLM. (Local, open-source models are allowed. A 3rd-party LLM may only ever be an
  *optional* add-on that is off by default.)

### Core features (target scope)

1. **Hybrid job recommendations:** eligibility rules → weighted scoring → semantic similarity.
2. **Context-aware matching:** different behaviour for *students*, *fresh graduates*,
   *career shifters*, and *experienced professionals*.
3. **Explainable scores:** every score comes with a per-component breakdown and plain-English reasons.
4. **Career path recommendations:** next roles plus the skill gaps to reach them.
5. **Resume upload and information extraction:** PDF/DOCX → skills, education, experience.
6. **Guest demo and registered users:** try it without signing up, or keep data with an account.
7. **Strict user data isolation:** a user can never read or change another user's data.
8. **Automated tests and API documentation:** pytest suite plus OpenAPI docs via FastAPI.

---

## 2. Current status

> Update this section at the end of every milestone.

| Item | Status |
|---|---|
| Git repo | `main` = M0–M7 (`cf2c326`; its message says "through M6" but it includes M7, kept as is because it's published). `m8-m9` = M8+M9 (`8d4c419`). `m10-polish` = M10 commits (local, not pushed) |
| `docker-compose.yml` | ✅ Postgres 16 + pgvector (`pgvector/pgvector:pg16`), container `careermatch-db` |
| Database | ✅ Running and healthy on **host port 55432**; `vector` extension 0.8.7 already enabled |
| `.env` / `.env.example` | ✅ `POSTGRES_PASSWORD`, `DATABASE_URL` (driver: `postgresql+psycopg`, i.e. psycopg 3) |
| Python venv | ✅ `.venv` with **Python 3.15.2**; backend installed editable (`pip install -e "backend[dev,semantic]"`). pypdf/python-docx are present from the compatibility check but are declared only in M7 |
| 3.15 compatibility | ✅ Verified by a smoke test on 2026-12-02: FastAPI 0.165, SQLAlchemy 2.1.9, pydantic 2.14, psycopg 3.3.9, argon2, PyJWT, pgvector query against the Docker DB, torch 2.15 (CPU) + sentence-transformers `all-MiniLM-L6-v2` (384-dim) embeddings all work |
| Root `.gitignore` | ✅ Ignores `.env*` (except `.env.example`), `.venv/`, caches, uploads, `node_modules/` (verified with `git check-ignore`) |
| Backend foundation (M0) | ✅ FastAPI app factory, settings, sync SQLAlchemy engine/session, `Base` with naming convention, Alembic configured (no revisions yet), health module |
| Endpoints | ✅ `GET /api/v1/health`, `GET /api/v1/health/db` (verified live against the dev DB: 200, pgvector 0.8.7) |
| Schema (M1) | ✅ 7 tables (see §6.0), 2 migrations; applied to **both** `careermatch` and `careermatch_test` (head `eb997a2fc9d1`); `alembic check` clean |
| Auth (M2) | ✅ register, login (JWT), guest sessions, `GET /me`, `CurrentUser` dependency, guest purge command (see §6.5) |
| Profiles and skills (M3) | ✅ `/me/profile` CRUD + `/me/profile/skills`; public `GET /skills` search; 79-skill vocabulary seeded in the dev DB (`python -m app.scripts.seed_skills`); migration `5dd0bd9bb266` |
| Job catalogue (M4) | ✅ public `GET /jobs` (filters, full-text search, sort, pagination) + `GET /jobs/{id}`; admin-only `/admin/jobs` create/update/list; 62 sample jobs seeded in dev DB; migration `2346e151eb72` |
| Recommendations (M5) | ✅ rule-based engine `rules-v1` (eligibility / compatibility / potential + explanations); `GET /me/recommendations`, `GET /me/recommendations/{job_id}` |
| Semantic matching (M6) | ✅ local all-MiniLM-L6-v2 (offline, lazy background load), pgvector storage with hash-based refresh, `semantic` component; 62 sample jobs embedded in dev DB |
| Career paths (M8, M10) | ✅ 15 curated roles in `backend/data/career_roles.json` (validated on load, no DB table); pure engine `career-v2` (skill alternatives + semantic component); public `/career-roles`, personal `/me/career-recommendations` |
| Hardening (M10) | ✅ auth rate limiting, guest → account conversion, security headers, JSON 500s, query-budget tests, Playwright e2e suite, production-style Docker stack |
| Saved jobs + feedback (M9 backend) | ✅ `/me/saved-jobs`, `/me/recommendations/{job_id}/feedback`; migration `a7b5bbfd0b3b`; CORS setting |
| Resumes (M7) | ✅ PDF/DOCX upload/replace to private local storage, layered validation, local text extraction, rule-based suggestions, explicit apply, delete, account deletion (`DELETE /me`), orphan sweeper; migration `9d8f997d59d3` |
| Tests | ✅ see §10 Milestone 10 for the final counts (backend pytest, frontend Vitest, Playwright e2e); ruff, ESLint, `tsc`, `alembic check` clean; DBs at head `a7b5bbfd0b3b` |
| Test database | ✅ `careermatch_test` auto-created and migrated; each test runs in a rolled-back transaction |
| Frontend (M9) | ✅ `frontend/`: React 19.3 + TS 6.0 + Vite 8.4 + Tailwind 4.3 + React Router 8.5; all screens wired to the real API; verified live in a real browser (see §6.8) |

**Current milestone:** Milestone 10 ✅ complete (2026-12-02). This was the last planned milestone.

---

## 3. Technology stack

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.15 | Verified: pydantic, psycopg[binary], argon2-cffi, pgvector, torch, sentence-transformers, scikit-learn, pypdf all ship 3.15 wheels |
| Web framework | FastAPI | Auto-generated OpenAPI docs at `/docs` and `/redoc` |
| Validation | Pydantic v2 + pydantic-settings | Request/response schemas and typed config |
| ORM | SQLAlchemy 2.1.x (typed `Mapped[...]` style) | **Synchronous** sessions (see §5) |
| DB driver | psycopg 3 (`psycopg[binary]`) | Matches `DATABASE_URL` scheme `postgresql+psycopg://` |
| Database | PostgreSQL 16 + pgvector | Runs in Docker only |
| Migrations | Alembic | Every schema change goes through a migration |
| Auth | JWT access tokens (PyJWT) | HS256, 60-minute access tokens; user re-checked in DB per request |
| Password hashing | Argon2 (`argon2-cffi`) | Never store or log plain passwords |
| Embeddings | `sentence-transformers` + `all-MiniLM-L6-v2` (local, 384-d, CPU) | Optional `[semantic]` extra; lazy background load; rules-only fallback (see §6.3) |
| Resume parsing | `pypdf` (PDF), `python-docx` (DOCX) | Rule-based extraction, no LLM |
| Testing | pytest, httpx (FastAPI `TestClient`), pytest-cov; Playwright (`@playwright/test`) for e2e | e2e uses the installed Edge by default (no browser download) |
| Lint/format | ruff | `ruff check` + `ruff format` |
| Frontend | React 19 + TypeScript 6 (strict) + Vite 8 + Tailwind CSS 4 + React Router 8 | In `frontend/`. TypeScript is pinned to 6.0.x because typescript-eslint doesn't support TS 7 yet. Tests: Vitest + Testing Library + jsdom; lint: ESLint 10 + typescript-eslint + react-hooks |
| Infra | Docker Compose | DB now; backend container optional later |

Dependencies are declared in `backend/pyproject.toml` (created in Milestone 0). Pin versions
there and install with `pip install -e "backend[dev]"`.

---

## 4. Environment and infrastructure rules (important)

- **The project database is the Docker container `careermatch-db`, at `localhost:55432`.**
  Port 55432 is deliberate: the developer has a **separate local PostgreSQL installation**
  (likely on 5432) that must **never be touched**. Do not connect to it, change it, or
  stop or start its service.
- Database name/user: `careermatch` / `careermatch`. Password lives only in `.env`.
- Test database: a separate database `careermatch_test` **in the same Docker container**
  (created automatically by the test setup). Tests must never run against `careermatch`.
- **Never run `docker compose down -v`** or delete the `careermatch_data` volume without
  explicit approval: it destroys all data.
- Never commit `.env`. Only `.env.example` (with placeholder values) is committed. When a new
  setting is added, add it to **both** `.env.example` and `core/config.py`.
- Never print or echo secret values (passwords, JWT secret) in output, logs, or docs.
- The repo lives inside **OneDrive**. Sync can lock files or slow things down with `.venv`
  and `node_modules`. If that happens, suggest excluding those folders from sync instead
  of moving the project.
- Shell: Windows. Prefer commands that work in PowerShell; give PowerShell variants in docs.

### Common commands

Run everything from the **project root** with the venv activated. Commands marked *(planned)*
won't work until the milestone that creates them.

```powershell
# Database
docker compose up -d                 # start DB
docker compose ps                    # check health
docker exec -it careermatch-db psql -U careermatch -d careermatch

# Python env
.\.venv\Scripts\Activate.ps1
pip install -e "backend[dev,semantic]"   # drop ",semantic" for a rules-only install

# API: http://localhost:8000/docs
uvicorn app.main:app --reload --app-dir backend

# Tests and lint
pytest backend                          # all (integration tests need Docker DB up)
pytest backend -m "not integration"     # unit only, no DB
pytest backend --cov=app
ruff check backend; ruff format backend

# Data / maintenance
python -m app.scripts.seed_skills      # load backend/data/skills.json (idempotent, never deletes)
python -m app.scripts.seed_jobs        # skills + 62 SAMPLE jobs (idempotent) + embeddings
python -m app.scripts.embed_jobs [--force]   # (re)embed jobs whose text changed (offline)
python -m app.scripts.make_admin EMAIL [--revoke]   # grant/revoke catalogue admin (CLI only)
python -m app.scripts.purge_guests     # delete expired guest accounts + their data (incl. resume files)
python -m app.scripts.cleanup_resume_files [--dry-run]   # delete unreferenced resume files (> 1 h old)

# Migrations
alembic -c backend/alembic.ini upgrade head
alembic -c backend/alembic.ini revision --autogenerate -m "describe change"
alembic -c backend/alembic.ini current

# Frontend (Milestone 9): http://localhost:5173, proxies /api to :8000
cd frontend; npm install; npm run dev     # EACCES on 5173? `npm run dev -- --port 5700` (Windows reserved ports)
npm test; npm run lint; npm run build     # Vitest, ESLint, tsc (app + node configs) + production build
npm run e2e                               # Playwright: own API (:8100, careermatch_e2e) + Vite (:5800)

# Production-style stack (separate project + volumes; never touches the dev DB) → http://localhost:8080
docker compose -p careermatch-prod -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose -p careermatch-prod -f docker-compose.yml -f docker-compose.prod.yml down   # (no -v)
```

- **Windows note:** Hyper-V/Docker can reserve port ranges that include 5173
  (`netsh interface ipv4 show excludedportrange protocol=tcp`). Don't change system
  networking: pick another port instead.

---

## 5. Architecture

### 5.1 Style: modular monolith

One deployable FastAPI application, split internally into **domain modules** (auth, profiles,
jobs, resumes, recommendations, career paths). Each module owns its own routes, logic, data
access, models, and schemas.

*Beginner explanation:* a monolith is simpler to build, test, and deploy than microservices.
"Modular" means we still keep clear boundaries, so the code stays organised and a module could
be split out later if ever needed.

### 5.2 Layers (inside every module)

```
HTTP request
   │
   ▼
router.py      → HTTP only: parse input (schemas), call a service, return a response.
   │              No SQL, no business rules.
   ▼
service.py     → Business logic and rules. Orchestrates repositories and other modules' services.
   │              Knows nothing about HTTP (no Request/Response, no HTTPException).
   ▼
repository.py  → Database access only (SQLAlchemy queries). No business rules.
   │
   ▼
models.py      → SQLAlchemy ORM tables.
schemas.py     → Pydantic models for API input/output (never return ORM objects directly).
```

**Rules**
- Dependencies point downward only: router → service → repository → models.
- A module may call **another module's service**, never another module's repository or models directly.
  *Exception:* ORM relationships/foreign keys may reference other modules' models by string name
  (`relationship("Skill")`, `ForeignKey("skills.id")`), with type-only imports under `TYPE_CHECKING`.
- Services raise **domain exceptions** (e.g. `NotFoundError`, `PermissionDeniedError`) from
  `app/core/exceptions.py`. A global exception handler maps them to HTTP status codes.
- Pure algorithmic code (scoring, eligibility, text extraction) lives in plain functions with no
  DB or HTTP dependency, so it is easy to unit test.

### 5.3 Planned directory layout

```
careermatch/
├── CLAUDE.md
├── README.md
├── docker-compose.yml
├── .env / .env.example
├── .gitignore
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/                    # migrations
│   ├── app/
│   │   ├── main.py                 # app factory, router registration, exception handlers
│   │   ├── core/
│   │   │   ├── config.py           # Settings (pydantic-settings, reads .env)
│   │   │   ├── database.py         # engine, SessionLocal, get_db dependency
│   │   │   ├── security.py         # argon2 hashing, JWT encode/decode
│   │   │   └── exceptions.py       # domain exceptions + handlers (incl. 422 without input echo)
│   │   ├── db/
│   │   │   ├── base.py             # Base (naming convention, tz datetimes), UUID + timestamp mixins
│   │   │   ├── types.py            # str_enum(): StrEnum → VARCHAR + CHECK
│   │   │   └── models.py           # imports every model module (Alembic + mapper registry)
│   │   ├── modules/
│   │   │   ├── health/             # liveness + DB readiness (M0)
│   │   │   ├── users/              # User model, repository, service, GET /me
│   │   │   ├── auth/               # register, login, guest; dependencies.py = CurrentUser
│   │   │   ├── profiles/           # /me/profile + skills; CandidateFacts read model for scoring
│   │   │   ├── skills/             # vocabulary: lookup by name/slug/alias, search, seeding
│   │   │   ├── jobs/               # catalogue: public browse, admin CRUD, seed.py (sample data)
│   │   │   ├── resumes/            # storage.py, files.py (validate/extract), parser.py (rules), service, router
│   │   │   ├── recommendations/    # hybrid engine + explanations
│   │   │   │   └── engine/         # config, components, eligibility, explain, core, results, text
│   │   │   ├── career_paths/       # catalog.py (JSON → validated roles), engine.py (pure), service, router
│   │   │   └── saved_jobs/         # bookmarks (user-owned)
│   │   ├── shared/
│   │   │   ├── enums.py            # CareerStage, WorkMode, …, JobSource, JobCategory, ProficiencyLevel
│   │   │   ├── schema_types.py     # reusable Pydantic field types (ShortText, Currency, HttpsUrl, …)
│   │   │   ├── facts.py            # CandidateFacts, JobFacts: plain engine inputs (no ORM)
│   │   │   └── embeddings/         # Embedder protocol, lazy SentenceTransformerEmbedder, provider (M6)
│   │   └── scripts/                # seed_skills/seed_jobs/embed_jobs, purge_guests, make_admin, cleanup_resume_files, e2e_server
│   ├── data/                       # skills.json (M3), jobs.json (M4 templates), career_roles.json (M8)
│   └── tests/
│       ├── conftest.py             # test DB, client, auth helpers
│       ├── unit/                   # pure logic (no DB)
│       └── integration/            # API + DB
├── docs/                           # API.md (endpoint overview), PORTFOLIO.md (interview notes), screenshots/
├── docker-compose.prod.yml         # production-style stack (M10)
└── frontend/                       # React + TS + Vite + Tailwind (M9)
    ├── vite.config.ts              # /api dev proxy → API_PROXY_TARGET (default :8000), Vitest config
    ├── playwright.config.ts        # e2e: starts its own API + Vite, or E2E_BASE_URL
    ├── e2e/                        # Playwright specs, helpers, synthetic resume fixtures
    ├── nginx/                      # production nginx config + security headers/CSP
    ├── Dockerfile                  # build → nginx image
    └── src/
        ├── api/                    # client.ts (fetch, token, errors), endpoints.ts, types.ts
        ├── auth/                   # AuthContext (session, expiry, 401 → sign-out), storage, RequireAuth
        ├── components/             # ui.tsx (kit), Layout, jobs, scoring, SkillPicker, icons
        ├── hooks/useAsync.ts       # data loading with stale-response protection
        ├── lib/format.ts           # labels, formatting, profile checklist
        ├── pages/                  # one file per screen
        └── __tests__/              # Vitest + Testing Library
```

Each module folder contains `router.py`, `service.py`, `repository.py`, `models.py`,
`schemas.py` (omit files a module doesn't need).

### 5.4 Key decisions (and why)

| Decision | Why |
|---|---|
| **Sync SQLAlchemy** (not async) | Simpler to learn, debug, and test. FastAPI runs sync endpoints in a thread pool, which is plenty for this project. The CPU-heavy parts (embeddings) wouldn't benefit from async anyway. |
| **UUID primary keys** | IDs can't be guessed or enumerated (`/resumes/1`, `/resumes/2`, …), which adds a layer of defence for data isolation. |
| **API versioned at `/api/v1`** | Lets the API evolve without breaking clients. |
| **Timezone-aware UTC timestamps** (`timestamptz`) | Avoids time-zone bugs. |
| **Embeddings behind an interface** | Tests run fast without downloading a model, and the model can be swapped without touching the engine. |
| **Rule-based resume extraction** | Free, deterministic, testable, and meets the no-LLM requirement. |
| **Seeded sample job data** | No paid job APIs. Data is clearly labelled as sample/synthetic. |
| **Guests are real (temporary) users** | Guests go through the same auth and isolation code path as registered users, so there's no second code path to secure (see §6.5). |

---

## 6. Domain design

### 6.0 Database schema (Milestone 1)

All tables: `id` UUID PK (Python `uuid4` + server `gen_random_uuid()`), `created_at`/`updated_at` `timestamptz`.

```
users ──1:1── candidate_profiles ──1:N── profile_skills ──N:1──┐
  (CASCADE)        (CASCADE)                (RESTRICT)          ▼
                                                              skills ──1:N── skill_aliases
jobs ──1:N── job_skills ──N:1─────────────────(RESTRICT)───────▲        (CASCADE)
   (CASCADE)
```

| Table | Kind | Key columns / rules |
|---|---|---|
| `users` | user account | `email` unique + must be lowercase; CHECK: guest (no email/password, has `expires_at`) **xor** registered (email + password, no expiry); `is_active`; `is_admin` (M4, CHECK: never for guests) |
| `candidate_profiles` | **user-owned** | `user_id` unique FK (one profile per user, CASCADE); `career_stage`; `current_title`; `target_roles` text[] (≤ 10, M3); `years_experience` 0–60; `education_level`; `preferred_work_mode` (NULL = any); `desired_salary_min` + ISO `salary_currency` (both or neither) |
| `profile_skills` | **user-owned** (via profile) | unique (`profile_id`, `skill_id`); `proficiency` 1–5; `years_used` ≥ 0 |
| `resumes` | **user-owned** (M7) | `user_id` unique FK CASCADE (one per user); `storage_key` unique + CHECK `^[0-9a-f]{32}\.(pdf\|docx)$`; sanitised `original_filename` (display only); `file_format`, `content_type`, `size_bytes` > 0, `sha256`, `page_count`; `extraction_status` succeeded\|no_text\|failed + `extraction_error` code; `text_characters`; `suggestions` JSONB; `applied_at`. Extracted raw text is **not** stored |
| `skills` | reference | `name`, `slug` (lowercase) both unique; `category` |
| `skill_aliases` | reference | `alias` unique + lowercase → `skill_id` (CASCADE) |
| `jobs` | reference | `category`, `work_mode`, `employment_type`, `seniority`, `min_years_experience`, `min_education_level`, **monthly** salary range (min ≤ max, currency required), `source` `sample`\|`external` (CHECK), `external_url` (required iff external, https only), `source_key` (unique, for idempotent imports), `is_active`, `search_vector` (generated tsvector, GIN index); indexes (`is_active`, x) for x in seniority, category, work_mode, created_at |
| `job_skills` | reference | unique (`job_id`, `skill_id`); `is_required`; `min_proficiency` 1–5 |
| `saved_jobs` | **user-owned** (M9) | unique (`user_id`, `job_id`); both FKs CASCADE; max 200 per user (service) |
| `recommendation_feedback` | **user-owned** (M9) | unique (`user_id`, `job_id`); `verdict` relevant\|not_relevant; optional `reason` (CHECK: only with not_relevant); both FKs CASCADE |

Decisions:
- **Enums are VARCHAR + CHECK** (`app/db/types.py::str_enum`), not native PG enums. That gives the same
  safety, and adding a value is an ordinary migration. Stored strings are the enum values.
- **ON DELETE rules live in the DB** (`passive_deletes=True` in the ORM), so cascades also work for
  raw SQL (e.g. guest cleanup). Skills in use are **RESTRICT**ed and can't be deleted silently.
- **Every FK column is indexed** (enforced by a unit test).
- Emails are normalised to lowercase **by the service layer** (M2); the CHECK constraint is a safety net.
- `updated_at` is refreshed on ORM updates only (`onupdate`), not by raw SQL.
- Deferred to later milestones: education/experience history entries (if ever needed).
- Career roles are **not** tables (decided in M8, see §6.6).
- The pgvector migration's downgrade is intentionally a no-op (the extension pre-existed on dev).
- Alembic autogenerate does **not** detect new CHECK constraints on existing tables. Add them by
  hand in the migration (see `5dd0bd9bb266`).

### 6.0.1 Profiles and skills API (Milestone 3)

- The skill vocabulary is shared reference data (`backend/data/skills.json`, seeded idempotently).
  Users add skills by **name, slug, or alias** (`"postgres"` → PostgreSQL); unknown names get
  422 `unknown_skill`. Users can never create vocabulary entries.
- Matching normalises input (trim, collapse spaces, lowercase) and resolves slug, then name,
  then alias. A unit test guarantees no alias maps to two skills.
- Profile-skill entries are addressed by their own UUID under `/me/profile/skills/{id}`. The
  repository query joins to the profile and filters `user_id`, so another user's id → 404, with the
  same body as a non-existent id.
- Request schemas use `extra="forbid"`, so `user_id`/`profile_id`/`id` in a body → 422.
- Optional text: trimmed, and blank becomes null. Currency is uppercased. Target roles are
  trimmed and de-duplicated case-insensitively (≤ 10). Salary amount + currency must be set together,
  checked on the *merged* state for PATCH (422 `invalid_salary`). Max 100 skills per profile.
- Pydantic gotcha: put `max_length`/`pattern` on the inner type (`Annotated[str, Field(...)] | None`).
  On `str | None` they crash on an explicit null (500), as a regression test covers.
- **`CandidateFacts`** (`profiles/schemas.py`) is the immutable snapshot the recommendation engine
  will consume: `skills` as `{slug: proficiency}`, `text` for embeddings. Build it with
  `profiles.service.get_candidate_facts(db, user_id)`; scoring code must not use ORM objects.

### 6.0.2 Job catalogue (Milestone 4)

- **Sample vs real:** `source = sample` means synthetic demo data. Every job response carries
  `source`, `is_sample`, and `listing_notice` ("…not a real job opening and cannot be applied
  to"), and list pages add a `notice`. Samples can't have an `external_url` (DB CHECK).
  `external` listings must link to the original https posting. **Never** present sample jobs as
  live opportunities in any UI or copy.
- **Sample dataset:** `data/jobs.json` holds 24 role templates × seniority variants = 62 jobs across
  backend, frontend, full-stack, data, AI/ML, cybersecurity, cloud/DevOps, and IT support.
  Companies are **fictional**. `jobs/seed.py` expands the templates (titles by seniority, required-skill
  `min_proficiency` by level, a sample footer in each description). Upsert is by `source_key`;
  it never deletes and never re-activates a job an admin deactivated.
- **Admin:** `users.is_admin` is set only by `python -m app.scripts.make_admin`. `/admin/*`
  routes use `CurrentAdmin` (403 `admin_required` for users and guests; revocation is immediate
  because the user is re-read per request). A structural test asserts every `/admin/*` route returns
  403 for non-admins. There is no hard delete: unpublish with `PATCH {"is_active": false}`.
- **Browsing:** `/jobs` shows active listings only and contains no user data. Filters: `q` (full-text,
  `websearch_to_tsquery`, title > company > description weighting), `category`, `work_mode`,
  `employment_type`, `seniority` (repeatable), `skills` (repeatable, ALL must match, aliases
  accepted), `location`/`company` (case-insensitive substring, wildcards escaped), `source`,
  `max_years_experience`, `min_salary` + `currency` (required together). Sort: `relevance`
  (default with q), `newest` (default otherwise), `oldest`, `salary_high`, `salary_low`, `title`;
  ties broken by id. Pagination: `limit` 1–100, `offset` ≤ 10 000, response `{items, total, limit, offset, notice}`.
- **Validation:** unknown skill → 422 `unknown_skill`; the same skill twice (incl. via alias,
  across required/nice lists) → 422 `duplicate_skill`; PATCH validates the merged salary/source state
  (422 `invalid_job`); a skill list in PATCH replaces that list (old rows are flushed first to
  satisfy the unique constraint).
- Salaries are **monthly** amounts in their own currency; no FX conversion (filters require a currency).

### 6.1 Career stage (context-aware matching)

`career_stage` on the profile (`student`, `fresh_graduate`, `career_shifter`, `experienced`) changes
both **eligibility rules** and **component weights**. Weights live in
`recommendations/engine/config.py` (`DEFAULT_WEIGHTS`); each stage sums to 1.0, and `ScoringConfig`
validates this at construction.

| Component | student | fresh grad | shifter | experienced |
|---|---|---|---|---|
| skills (required coverage + 20% nice-to-have) | .26 | .26 | .22 | .22 |
| proficiency (depth vs expected level) | .08 | .10 | .10 | .14 |
| experience | .04 | .06 | .08 | .16 |
| seniority | .10 | .10 | .10 | .12 |
| education | .14 | .12 | .04 | .04 |
| location | .08 | .08 | .08 | .06 |
| work_mode | .08 | .08 | .08 | .06 |
| role_relevance (target roles vs title/category) | .08 | .06 | .12 | .06 |
| salary (same currency only) | .04 | .04 | .04 | .06 |
| semantic (M6; embedding similarity) | .10 | .10 | .14 | .08 |

When semantic similarity is unavailable, its weight is shared out among the rest like any unknown
component, so rules-only scores keep the same relative balance.

Context rules (all in `ScoringConfig`):
- **Project credit:** students, fresh graduates and shifters get up to 1 effective year, scaled by
  required-skill coverage. A skilled junior isn't penalised for having no job history.
- **Career shifters:** previous-career years count at 0.3×. Their estimated level is entry. Their
  current title is *not* used as a target role.
- **Students:** education below the requirement scores 0.8 (assumed in progress). For others, ≥ 4
  effective years count as an equivalent (0.7).
- **Internships:** only for students and fresh graduates (hard rule).

### 6.2 Recommendation pipeline (`hybrid-v2`: M5 rules + M6 semantic component)

```
CandidateFacts + JobFacts (app/shared/facts.py: plain dataclasses, no ORM)
  1. eligibility   engine/eligibility.py → eligible | stretch | ineligible, with coded reasons
  2. compatibility engine/components.py  → 10 components (incl. semantic), each 0..1 or None
                   engine/core.py        → weighted average over KNOWN components, 0..100
  3. potential     compatibility recomputed with the job's skill gaps closed (≥ compatibility)
  4. explanation   engine/explain.py     → strengths, skill gaps, suggestions, summary
```

- **Three separate signals:** *eligibility* covers hard requirements, *compatibility* is profile fit
  now, *potential* is fit after learning the listed skills. Responses include a `DISCLAIMER` saying
  scores are **not** a prediction or probability of being hired. A test bans words such as
  "probability", "chance", "likely" and "odds" from all generated text.
- **Hard rules (ineligible):**
  - internship outside the allowed stages;
  - seniority above the stage cap (student/fresh: entry, shifter: mid) without the required years;
  - experience shortfall beyond the stage tolerance (1 year for students/fresh grads, 2 otherwise);
  - candidate has skills but **none** of the required ones.
  
  **Stretch:** some required skills missing, slightly short on experience, or one seniority step up.
  **Unknown data never makes a job ineligible.**
- **Unknown ≠ 0:** a component returning `None` is excluded, and its weight is shared out over the
  known components (`effective_weight`). `data_completeness` is the share of weight actually scored.
  Contributions always sum to the score (tested).
- **Neutral results** (score 1.0 only because the job asks nothing, e.g. no experience
  requirement or a remote role) are never listed as strengths.
- **Ranking:** eligible and stretch before ineligible, then compatibility, potential, title, id
  (a total order, so results are deterministic).
- **Extending (M6):** add a component function `(candidate, job, ctx) -> ComponentScore`, register it
  in `components.COMPONENTS`, add a label in `config.COMPONENT_LABELS` and weights per stage.
  Precomputed signals (e.g. embedding similarity) arrive via `ScoringContext.signals` /
  `rank(..., signals_by_job=...)`.
- **Purity:** a test parses the engine's imports and fails on any of sqlalchemy, fastapi, pydantic,
  `app.core`, `app.db`, or other modules.

### 6.3 Semantic matching (Milestone 6)

```
request ─► recommendations/semantic.py (outside the pure engine)
             ├─ get_embedder(): SentenceTransformerEmbedder (app/shared/embeddings), lazy and offline
             ├─ profiles.service.get_profile_embedding(caller only): reuse if hash matches, else embed + upsert
             ├─ jobs.service.refresh_job_embeddings(jobs being scored): embed only missing/stale
             └─ jobs.service.job_similarities(): cosine computed in PostgreSQL (pgvector <=>)
           ─► engine.rank(..., signals_by_job={job_id: {"semantic_similarity": 0.63}})
```

- **Model:** `sentence-transformers/all-MiniLM-L6-v2` (384-d, CPU, about 90 MB, cached locally).
  Settings: `SEMANTIC_MATCHING_ENABLED`, `EMBEDDING_MODEL` (must output 384-d, otherwise it's
  rejected as unavailable), `EMBEDDING_ALLOW_DOWNLOAD` (default false: `local_files_only` plus HF
  offline env vars), `EMBEDDING_WARMUP_ON_STARTUP`.
- **Lazy, non-blocking loading:** importing torch takes about 5 s warm and up to about 50 s on a cold
  OneDrive disk. The model loads in a daemon thread, started at app startup but never awaited.
  Requests never wait: until it's ready the response reports `semantic.status = "warming_up"` and
  scores are rules-only. A load failure means `unavailable` until restart; the app never crashes.
  Logs show the model name and error type only, never text.
- **Engine component `semantic`:** cosine similarity `s` maps linearly to a score from
  `semantic_low = 0.40` (→ 0) to `semantic_high = 0.75` (→ 1). These were calibrated on the
  sample catalogue: same field 0.65–0.81, adjacent fields 0.55–0.66, unrelated 0.31–0.50.
  Reasons say "closely / somewhat / not closely related in meaning (text similarity 0.62)".
  The semantic score is **compatibility only**: it never changes eligibility (tested for every
  stage at similarity 0 and 0.99), and it isn't a hiring probability. Similarities are rounded to
  4 decimals, because batch and single encoding differ by about 1e-7, so ranking stays deterministic.
- **Status in every response:** `semantic.status` is one of `available`, `warming_up`,
  `unavailable`, `disabled` or `no_profile_text` (the profile has no target roles, skills, title
  or summary yet), plus the model name and a plain-language detail.
- **Texts embedded:**
  - **Candidate:** target roles, current title, headline, field of study, skills with levels, and
    summary. Location, salary and stage are left out on purpose; the rules handle those.
  - **Job:** title, a plain-English field name, required and nice-to-have skills, then the first
    700 characters of the description.
  - **Boilerplate is stripped:** shared sample text (the footer and seniority blurbs in
    `jobs/sample_text.py`) is removed before embedding. Before that fix it pushed unrelated
    similarities to about 0.45.
- **Storage** (migration `29dfe9729700`): `job_embeddings` and `profile_embeddings`.
  - **Columns:** owner FK (CASCADE), `model`, `content_hash` = sha256(model + text), and
    `embedding vector(384)`.
  - **Keys and index:** unique (owner, model); HNSW `vector_cosine_ops` index (m=16,
    ef_construction=64) on job vectors.
  - **Freshness:** guaranteed by the hash check whenever a job or profile is scored. Any edit to
    the embedded text, through the API or SQL, means that one row is re-embedded. Edits outside
    the text (salary, location) don't trigger re-embedding.
  - **Writes are upserts** (`ON CONFLICT … DO UPDATE`).
- **Isolation:** only the caller's profile is embedded or read (`user_id` from the token). Vectors
  and texts never appear in API responses (a test walks every response for long number lists).
- **CLI:** `python -m app.scripts.embed_jobs [--force]` embeds missing/stale jobs (a second run
  reuses all 62). `seed_jobs` calls it at the end (best effort; `--no-embed` skips it).
- **Performance** (measured, real model, 62 jobs): load 4.8 s (background); first recommendation
  request 0.74 s (embeds everything); repeat 0.04 s. CLI embedding of 62 jobs: 0.7–0.9 s.
- **Tests never load the real model:** an autouse fixture disables semantics, and the `fake_embedder`
  fixture (`tests/fakes.py`: deterministic md5 bag-of-words) opts in. An opt-in real-model test:
  `$env:CAREERMATCH_REAL_MODEL="1"; pytest backend -k real_model -s`.
- **Alembic gotcha:** autogenerate writes `pgvector.sqlalchemy.vector.VECTOR` without the import;
  add `import pgvector.sqlalchemy` by hand.

### 6.4 Resume upload and extraction (Milestone 7)

```
PUT /me/resume (multipart "file")
  → RequestSizeLimitMiddleware (413 request_too_large before parsing; MAX_REQUEST_BYTES 6 MiB)
  → files.validate_upload: size (empty 422 / > RESUME_MAX_BYTES 413) → extension (.pdf/.docx, 415)
      → declared MIME must match (415 mime_type_mismatch) → signature (%PDF- / ZIP+word/document.xml,
        422 invalid_file_content) → structure: pypdf open, encrypted (422 encrypted_pdf), > 30 pages
        (422 too_many_pages); DOCX zip-bomb limits (1000 entries, 50 MB, ratio 200) and macros
        (422 macro_enabled_document); unreadable → 422 malformed_file
  → files.extract_text (pypdf / python-docx incl. tables; no OCR) → succeeded | no_text | failed
  → parser.parse_resume(text, skill vocabulary, today) → suggestions JSON (+ draft_apply_payload)
  → storage.save (random key, atomic write) → upsert row → commit → delete the old file (on replace)
```

- **Storage:** `RESUME_STORAGE_DIR`, default `<project>/var/resumes` (git-ignored, never served).
  - **Keys:** `<uuid4 hex>.<ext>`, validated by regex *and* a resolved-path check on every access.
  - **Writes:** atomic (temp file + `os.replace`), with mode 0600 where supported.
  - **Original filename:** sanitised and stored for display only. Downloads always use
    `resume.<ext>` plus `nosniff` and `no-store`.
  - **Tests:** a temp directory via the autouse `resume_storage` fixture
    (`override_resume_storage`).
- **Parser** (`resumes/parser.py`, pure; `resume-rules-v1`). Everything carries a confidence label.
  - **Name:** from the header lines.
  - **Contact details:** emails, phones (10–15 digits, never year ranges) and LinkedIn/GitHub links.
  - **Job titles:** short experience lines containing a title word.
  - **Skills:** vocabulary names and aliases matched on word boundaries. Short and common-word
    terms are skipped or matched case-sensitively (e.g. "Excel", not "excel at"; never bare
    "go", "rest" or "next").
  - **Education:** the highest degree found, plus a field of study and PH shortcuts such as BSIT.
    "Expected/ongoing" → low confidence.
  - **Years of experience:** "N years of experience" is used if stated (medium). Otherwise merged
    date ranges outside the Education section (low; "Present" counts up to `today`).
  - **Summary:** taken from a Summary/Profile section.
- **Review, then apply (never automatic):**
  - **Upload changes no profile data.** `draft_apply_payload` holds only medium/high-confidence
    values for real profile fields, and never the name or contact details. Skills are included
    without a proficiency, which is never guessed.
  - **The client sends exactly what the user approved** to `POST /me/resume/apply`:
    `{career_stage?, profile?: ProfileUpdate, skills?: [ProfileSkillCreate]}`.
  - **`profiles.service.apply_approved_update` runs in one transaction:**
    - it creates the profile only if missing (which requires `career_stage`);
    - it changes only the profile fields sent;
    - it adds only skills not already present, and never modifies existing ones;
    - unknown skill → 422 with nothing applied.
- **Deletion:** `DELETE /me/resume` deletes the row and then the file. `DELETE /me` (new) deletes
  the account. `users.service._delete_users` collects file keys, deletes the users (CASCADE: profile,
  skills, resume row, embeddings), commits, then removes the files. Guest purge uses the same path.
  `cleanup_resume_files` sweeps unreferenced files older than 1 hour (crash or raw-SQL leftovers).
- **Privacy:**
  - **Logs** carry the user id, format, size and status codes only; pypdf's logger is raised to
    ERROR.
  - **Error messages** are fixed strings, with no filenames or content.
  - **Responses** never include the storage key, path, sha256 or raw text.
  - **XML:** python-docx parses with `resolve_entities=False` (no XXE).
- **Upload route** is a sync `def` (CPU/DB work in the threadpool) and reads at most
  `RESUME_MAX_BYTES + 1` bytes.

### 6.5 Users, guests, and data isolation

- `users` table has an `is_guest` flag and an `expires_at` for guests (DB-enforced, see §6.0).
  `POST /api/v1/auth/guest` creates a temporary guest user and returns a JWT.
  Expired guest data is purged by `python -m app.scripts.purge_guests` (CASCADE removes their data).
- **Protected endpoints** declare `current_user: CurrentUser` (or `CurrentRegisteredUser` to
  exclude guests) from `app/modules/auth/dependencies.py`.
- **Auth/security decisions (M2):**
  - Argon2id (argon2-cffi defaults); hashes are upgraded on login if parameters change.
  - HS256 JWT access tokens with claims `sub, iat, exp, iss, type`; the algorithm list is
    pinned (rejects `alg: none`); `JWT_SECRET_KEY` is required (≥ 32 chars, `SecretStr`).
  - Registered tokens last `ACCESS_TOKEN_EXPIRE_MINUTES` (60). Guest tokens last exactly as long
    as the guest account (`GUEST_SESSION_HOURS`, 24), because guests can't log in again.
  - Every request **re-loads the user from the DB**: deleted, deactivated, or expired-guest users
    are rejected immediately (401), even with an unexpired token.
  - Login: the same 401 `invalid_credentials` for unknown email, wrong password, and inactive
    account; unknown emails still run a dummy Argon2 check (no timing-based email discovery).
  - Passwords use `SecretStr` (masked in repr/logs), 8–128 chars (the cap bounds hashing cost).
  - The 422 handler drops `input` from validation errors, so rejected passwords are never echoed.
  - Logs carry user ids only, never emails, passwords, hashes, or tokens (tested).
  - Registration returns 409 `email_taken` for duplicates. This is a deliberate usability
    trade-off: it does reveal that an email is registered (rate limiting, below, slows enumeration).
  - No refresh tokens or revocation (stateless JWT, 60 min). Decided in M10: not worth the
    revocation storage for a demo; the frontend signs out cleanly at expiry.
- **M10 hardening:**
  - **Rate limiting** (`core/rate_limit.py`): in-memory sliding windows per client IP: login
    10/min, register + guest conversion 20/h, guest creation 30/h → 429 `rate_limited` +
    `Retry-After`. Single-process only (documented). Tests: off by default via an autouse
    fixture, on with the `rate_limited` fixture. Behind nginx, uvicorn runs with
    `--proxy-headers` so the real client IP is used.
  - **Guest conversion:** `POST /auth/guest/convert` (CurrentUser, guests only, else 409
    `not_a_guest`) sets email + password + `is_guest=false` + `expires_at=NULL` in one
    commit on the same row, so all data is kept. It returns a new token.
  - **`SecurityHeadersMiddleware`:** nosniff, `X-Frame-Options: DENY`, `no-referrer`, COOP,
    `default-src 'none'` CSP on API responses (not `/docs`), and `Cache-Control: no-store` on
    `/me*` and `/auth*`.
  - **Unhandled exceptions** → JSON 500 `internal_error` (type and path logged, no details in
    the response).
  - **Token storage:** kept in localStorage (decision documented in README). Mitigated by the
    nginx CSP (`script-src 'self'`, `connect-src 'self'`) and short-lived tokens.
  - **Dependency audit (M10):** pip-audit and npm audit reported no known vulnerabilities.
- **Every user-owned table has a non-null `user_id` FK.**
- **Every repository method for user-owned data takes `user_id` as a required argument** and
  filters by it. There are no "get by id" helpers for user data that skip the owner check.
- `user_id` always comes from the authenticated token (`get_current_user`), **never** from
  the request body or query string.
- Accessing another user's resource returns **404** (not 403), so we don't reveal that it exists.
- Each user-owned endpoint gets a **cross-user isolation test** (user A creates, user B tries
  to read/update/delete → 404).
- **Structural guards** in `tests/integration/test_isolation.py` (read from the OpenAPI schema):
  no operation may accept `user_id`/`owner_id` (path, query, or JSON body), and every operation
  not in `PUBLIC_ENDPOINTS` must declare security and return 401 without a token. Adding a public
  endpoint means adding it to that allow-list on purpose.
- Shared reference data (jobs, skills, career roles) is read-only to normal users.

### 6.6 Career paths (Milestone 8)

```
backend/data/career_roles.json ──► career_paths/catalog.py (pydantic: CareerCatalog, cached)
                                        │ to_facts()
CandidateFacts (profiles.service) ──► career_paths/engine.py rank()  (pure; career-v2)
career_paths/semantic.py (profile vector + cached role vectors) ──┘ similarities
                                        │
                                        ▼ schemas.py → /me/career-recommendations[/{slug}]
```

- **Data, not tables (deviation from the original plan):** roles are read-only, curated and
  versioned with the code, so they're a validated JSON file (like the job templates).
  - This means no migration and no seeding step.
  - A typo fails loudly at load time, and a test checks every skill slug against `skills.json`.
  - If admins ever need to edit roles at runtime, move them to tables then.
- **Role fields:**
  - `slug`, `name`, `category` (a `JobCategory`, which links to job listings), `aliases`
    (for target-role matching), `summary`, `responsibilities`.
  - `core_skills` with `level` (proficiency typically expected for a first job) and optional
    `alternatives` (M10: any one satisfies the requirement, e.g. Python *or* Java/Go/C#/Node.js
    for Backend Developer, AWS/Azure/GCP for Cloud Engineer, React/Vue/Angular for frontend; an
    alternative may not also be core or recommended),
    `recommended_skills`, `entry_skills` (a subset of core: learn these first),
    `transferable_skills`.
  - `field_keywords`, `entry_friendly`, `related_roles`, `stepping_stones` (required when not
    entry-friendly).
  - `entry_pathways`, `learning_steps` (must cover every core skill; tested),
    `certifications`, `learning_topics`.
- **Engine:** `components` → weighted average over **known** components (unknown = weight shared
  out, never zero), with the same conventions as the job engine. Components and weights per stage
  are in `engine.WEIGHTS` (sums to 1.0, tested):

  | Component | student | fresh | shifter | experienced |
  |---|---|---|---|---|
  | core_skills (credit = min(1, best held option/level), missing 0) | .36 | .36 | .315 | .315 |
  | recommended_skills (share held) | .09 | .09 | .09 | .135 |
  | interest (target role = 1, route into a target = .6, related = .5, other = 0; unknown if no target matches the catalogue) | .225 | .225 | .225 | .135 |
  | education (field keywords incl. PH abbreviations BSIT/BSCS…: 1, else .4) | .225 | .18 | .045 | .045 |
  | experience (current title = role 1, related .7, experienced elsewhere .3, else unknown) | 0 | .045 | .045 | .225 |
  | transferable (3 held = full credit) | 0 | 0 | .18 | .045 |
  | semantic (M10: cosine 0.40 → 0 … 0.75 → 1, calibrated on 5 personas with the real model) | .10 | .10 | .10 | .10 |

  - **Rule weights** are the `career-v1` weights × 0.9 (`_RULE_WEIGHTS`). Rules-only scores are
    therefore identical to v1 when the model is unavailable (tested per stage).
  - **`data_completeness`** excludes the semantic weight when semantic matching is unavailable
    system-wide; it isn't the profile's fault.
  - **Role vectors** aren't stored in the DB. `career_paths/semantic.py` embeds the 15 role texts
    once per process and model (an in-memory cache keyed by content hash). The profile vector
    is the stored one shared with job matching. Responses carry `semantic.status` like jobs do.
  - **Plans are personalised:** a held alternative replaces the default skill in plan steps (a
    Java developer sees "Java" in the first step). Gaps for missing groups list the
    alternatives.

  - **Shifters:** an unrelated previous title is *unknown*, not a penalty.
  - **No usable data:** `fit_level = "unrated"` with a "not enough information" summary.
- **Outputs:**
  - `fit_score`, plus `potential_score` (core gaps closed).
  - `fit_level` (strong ≥ 75, good ≥ 55, moderate ≥ 35, low, unrated).
  - `readiness` (ready_now when ≥ 75 % of core skills are at level, building ≥ 40 %, early).
  - `skill_gaps` (entry skills first, then core, then supporting), `learning_plan` (steps with
    `have`/`completed`), `next_steps`, `strengths`, `data_completeness`.
  - `stepping_stone`: the best-fitting stepping-stone role, when it fits better and the role isn't
    entry-friendly (or readiness is early). It is computed in `rank()`, so `explain` also ranks the
    whole catalogue.
- **Guarantees (tested):**
  - Deterministic total order (fit, potential, name, slug), independent of input order.
  - Inputs are not mutated.
  - Wording ban (no probability/chance/likely/odds/guarantee); the `DISCLAIMER` says no model was
    trained.
  - Engine import purity: no sqlalchemy/fastapi/pydantic/app.core/app.db/app.modules.
- **API:** `GET /career-roles` (public, in `PUBLIC_ENDPOINTS`; `q`, `category`, `limit` ≤ 100,
  `offset`), `GET /career-roles/{slug}` (slug pattern-validated; 404 `career_role_not_found`),
  `GET /me/career-recommendations` (`category`, `limit` ≤ 50, `offset`; 404 `profile_not_found`),
  and `GET /me/career-recommendations/{slug}`. Guests use them like registered users.
- Skill display names come from `skills.service.names_by_slug(db)`.

### 6.7 Saved jobs and recommendation feedback (Milestone 9)

- **Saved jobs** (`saved_jobs` module):
  - `PUT /me/saved-jobs/{job_id}` saves an **active** job: 201 when new, 200 if already saved
    (idempotent). Inactive or unknown job → 404 `job_not_found`. Limit → 422
    `too_many_saved_jobs`.
  - `DELETE` → 204, or 404 `saved_job_not_found`.
  - `GET` lists newest first with `available` (false once unpublished) and the sample `notice`.
  - Jobs are fetched through `jobs.service.get_jobs_by_ids` (module boundaries respected).
- **Feedback** (`recommendations/models.py`, `repository.py`):
  - `PUT /me/recommendations/{job_id}/feedback` takes `{verdict, reason?}`. It upserts with
    `ON CONFLICT`; `reason` is only allowed with not_relevant (schema + DB CHECK).
  - `DELETE` → 204, or 404 `feedback_not_found`.
- **Effect:** `not_relevant` jobs are filtered out of `/me/recommendations` unless
  `include_dismissed=true`. The page reports `dismissed`. Items and details carry `saved` and
  `feedback`.
  - Feedback **never changes scores** (tested), and the engine is untouched.
  - The new fields are additive. The one existing test that pinned the exact key set was extended
    with `saved`/`feedback`.
- **Isolation:** every query filters by the token's `user_id`, so another user's bookmark or
  feedback answers 404. Account deletion and guest purge remove both (FK CASCADE, tested).

### 6.8 Frontend (Milestone 9; M10 updates at the end)

- **Dev setup:** `vite.config.ts` proxies `/api` → `http://127.0.0.1:8000`, so the browser sees one
  origin.
  - `VITE_API_BASE_URL` (in `frontend/.env`, see `.env.example`) targets another origin; that
    origin must be in the backend's `CORS_ORIGINS` (default localhost/127.0.0.1:5173).
  - CORS allows only listed origins, with no credentials (bearer header, no cookies). Tested.
- **API layer:** `src/api/client.ts` handles the base URL, `Authorization` header, JSON/multipart
  bodies and `ApiError {status, code, fieldErrors}` (422 detail lists become field messages).
  - Upload progress uses XHR; downloads go through a blob with a fixed filename.
  - Network failure → `network_error`.
  - `endpoints.ts` has one function per route; `types.ts` mirrors the Pydantic schemas (update
    both when an API changes).
- **Auth:**
  - `AuthContext` stores `{token, expiresAt, user}` in `localStorage` and re-validates via `/me`
    on load.
  - It signs out on any authenticated 401 and on a timer at token expiry, then shows a notice on
    the login page.
  - `RequireAuth` guards `/app/*` and returns the user to the requested page after login.
  - Guests are ordinary sessions with a banner.
  - Registering while a guest starts a new, empty account (no merge).
- **Data loading:** `useAsync(load, deps)` tags each result with its request key, so stale
  responses are ignored and `loading` is derived (it satisfies the React Compiler lint rules).
- **Honesty rules in the UI:**
  - Sample listings always show a "Sample listing" badge and the `listing_notice` / page `notice`.
  - Score disclaimers are shown on match and career pages.
  - Unknown components are labelled "unknown"; an unrated career shows "–", not 0.
  - Resume contact details are shown "for review only".
  - Example personas on the profile page are saved to the user's own profile through the normal
    API and labelled as examples.
- **Resume review:**
  - Each field shows *current → new* with a checkbox. Draft (medium/high-confidence) values are
    pre-ticked; low-confidence ones are not.
  - Skills need an explicit level, and ones already in the profile are disabled.
  - Only ticked values are sent to `POST /me/resume/apply`.
- **Verification:**
  - Vitest tests cover the client, session storage, auth flows, the recommendation
    dismiss/save flows, the score breakdown, career cards, and resume review/apply payloads.
  - Live checks: a scripted API run of all 12 required flows through the Vite proxy (32 checks)
    and a headless Microsoft Edge run of the main UI flows (21 checks, no console errors or 5xx).
    Both scripts were one-off and live outside the repo.
- **ESLint:** `eslint-plugin-react-refresh` was removed because its warnings only concern HMR
  for files that export helpers next to components.
- **M10:**
  - **Code splitting:** route-level `React.lazy` (initial JS 113.7 → 94.9 kB gzipped).
  - **Timeouts:** 30 s requests, 120 s uploads → `timeout` errors.
  - **Error boundary:** per page, keyed by path.
  - **Accessibility:** skip link; focus moves to `<main>` on navigation; Escape closes the mobile
    menu; `useDocumentTitle`; descriptive `aria-label`s on save and feedback buttons.
  - **Saved jobs:** "show more" paging.
  - **Guest conversion:** registering while a guest calls `/auth/guest/convert`.
  - **Resume review:** values already in the profile show "same as now" and aren't sent or
    counted.
  - **TypeScript:** `tsconfig.node.json` type-checks the configs and e2e with Node types; app code
    has no Node globals.
- **E2E (Playwright, `frontend/e2e/`):** 16 specs. `webServer` runs
  `python -m app.scripts.e2e_server` and Vite.
  - `e2e_server` derives `<db>_e2e` from `DATABASE_URL` (and refuses any other name), then
    creates, migrates and seeds it, deletes all users, uses `var/e2e-resumes`, and disables rate
    limits.
  - Selectors are role/label based; nav links are scoped to `navigation "Main"`.
  - Search-param checkboxes update inside a React transition: assert with `toBeChecked()`, not
    `check()`.
  - Fixtures are synthetic ("Alex Sample", example.com).

---

## 7. Coding conventions

### Python
- Type hints everywhere; SQLAlchemy 2 `Mapped[...]` / `mapped_column` style.
- `ruff format` + `ruff check` must pass. Line length 100.
- Naming: `snake_case` functions/vars, `PascalCase` classes, `UPPER_SNAKE` constants.
- Pydantic schemas: `XCreate`, `XUpdate`, `XRead` (responses). Use `model_config = ConfigDict(from_attributes=True)` for reads.
- Never return ORM models from routes; always use a response schema (`response_model=`).
- Config only through `app.core.config.settings`. No `os.getenv` scattered in code.
- No secrets, passwords, tokens, or resume contents in logs.
- Keep functions small; prefer clear code over clever code. Add short docstrings to
  non-obvious logic (especially scoring).

### API
- Prefix `/api/v1`. Plural resource nouns (`/jobs`, `/resumes`). `/me` for the current user's resources.
- Errors are JSON: `{"detail": "...", "code": "not_found"}`.
- Pagination: `?limit=&offset=` with sane max limits.
- Every endpoint has a `summary`, a tag, and response models, so `/docs` stays useful.

### Database
- All schema changes go through Alembic migrations, and autogenerated migrations are **reviewed by hand**.
- A migration must enable `CREATE EXTENSION IF NOT EXISTS vector` (don't rely on it already being on).
- Tables: plural `snake_case`. Columns: `id` (UUID), `created_at`, `updated_at` on all tables.
- Add indexes for FK columns and common filters; an HNSW index on vector columns once data exists.

### Frontend (from Milestone 9)
- TypeScript strict mode. Typed API client generated from or matched to the OpenAPI schema.
- Tailwind for styling; small reusable components; no heavy UI framework unless justified.

### Git
- Branch per milestone (e.g. `m1-database`); small focused commits; conventional-ish messages
  (`feat:`, `fix:`, `test:`, `docs:`, `chore:`).
- Only commit or push when the developer asks.

---

## 8. Testing strategy

- **Unit tests** (`tests/unit/`): pure logic: eligibility, scoring, weights, explanations,
  resume parsers, security helpers. Fast, no DB.
- **Integration tests** (`tests/integration/`): API + real Postgres test DB
  (`careermatch_test` in the Docker container). Use the `db_session` / `client` fixtures: each
  test runs inside a transaction that is rolled back, so tests don't leak data.
- Constraint tests assert the **constraint name** in the `IntegrityError` (see `assert_violates`
  in `tests/integration/test_models.py`), so they can't pass for the wrong reason.
- Never run downgrades or destructive migration tests against the dev DB.
- **Isolation tests**: required for every user-owned endpoint (see §6.5).
- Tests use the `FakeEmbedder` (`tests/fakes.py`, deterministic hashing; no model download).
- **Query budgets** (`test_query_budget.py`): max SQL statements per endpoint, and list cost
  that doesn't grow with page size (N+1 guard). Raise a budget only with a reason.
- **Rate limiting** is off in tests unless the `rate_limited` fixture is used.
- **End-to-end:** `cd frontend; npm run e2e` (needs the Docker DB and the venv). Never point
  it at the dev DB; `e2e_server` only accepts `*_e2e` databases.
- Target ≥ 80% coverage on `app/modules/*/service.py` and `recommendations/engine/`.
- A milestone is **not done** until its tests pass locally. Report real test output, never a claimed result.

---

## 9. Development rules (for Claude)

1. **Inspect before changing.** Read the relevant files and check the current state first.
2. **Never delete or overwrite existing files without asking.** Creating new files is fine
   within the approved milestone.
3. **Never modify the developer's local PostgreSQL installation.** Use only the Docker DB on port 55432.
4. **Explain important decisions and concepts in beginner-friendly language**: what, why, and
   the trade-off, briefly.
5. **Prefer simple, maintainable solutions.** No extra infrastructure (Redis, Celery, Kafka,
   Kubernetes, microservices) unless a real need is shown and approved.
6. **Work in milestones.** Finish one, run tests, report, and **wait for approval** before starting the next.
7. **Run relevant tests after implementing** and fix failures before reporting.
8. **Never claim a feature works unless it was actually run or tested.** Say clearly what is
   verified, what is untested, and what is a known gap.
9. **Keep documentation updated**: this file's §2 status, `README.md`, and `.env.example`.
10. **No paid APIs or services.** Core features must work offline with no external LLM.
11. Don't add dependencies casually. Justify each new package and add it to `pyproject.toml`.
12. Ask before destructive operations (dropping tables, resetting volumes, force-pushing, rewriting migrations that were already applied).

---

## 10. Milestone plan

Each milestone ends with tests passing, docs updated, a short report, and a **stop for approval**.

### Milestone 0: Foundations and hygiene ✅ (2026-12-02)
- Root `.gitignore`; `backend/pyproject.toml` (exact pins, ruff + pytest config).
- `app/main.py` app factory; `core/config.py` (settings from `.env`); `core/database.py`.
- `db/base.py` (`Base` + naming convention); Alembic configured (URL comes from settings, or from
  `config.attributes["database_url"]` in tests).
- Health endpoints: `/api/v1/health` (liveness) and `/api/v1/health/db` (readiness, 503 when down).
- Test setup: auto-creates `careermatch_test`, runs `alembic upgrade head` once per session;
  `alembic check` test guards against models drifting from migrations.
- `README.md` with setup steps.
- Verified: 12 tests pass; live server returns 200 on both health endpoints against the dev DB.

### Milestone 1: Database layer and migrations ✅ (2026-12-02)
- UUID PK + timestamp mixins; `str_enum` helper; shared domain enums.
- Models: `users`, `skills`, `skill_aliases`, `candidate_profiles`, `profile_skills`, `jobs`, `job_skills` (§6.0).
- Migrations: `f53ee22ad574` enable pgvector → `eb997a2fc9d1` initial schema. Applied to dev and test DBs.
- Transactional test fixture (each test rolls back; `commit()` in code becomes a SAVEPOINT).
- Tests: metadata conventions (UUID PK, tz timestamps, indexed FKs, explicit ON DELETE),
  relationships, every CHECK/UNIQUE/FK constraint, DB-level cascades and RESTRICT, migration
  head/linearity, `alembic check`, full downgrade → upgrade round-trip (test DB only).

### Milestone 2: Authentication, users, guests, isolation foundation ✅ (2026-12-02)
- `POST /auth/register` (201), `POST /auth/login` (JWT), `POST /auth/guest` (201, token + user),
  `GET /me`; email normalisation (strip + lowercase); Argon2id with rehash-on-login.
- `CurrentUser` / `CurrentRegisteredUser` dependencies; domain exceptions + JSON handlers;
  guest purge command. New deps: argon2-cffi, PyJWT, email-validator.
- Tests (54 new): token forgery (wrong key, `alg: none`, payload swap), expired, malformed and
  missing-claim tokens; deleted, deactivated, and expired-guest users; mass-assignment; no password
  echo in 422s; log hygiene; cross-user attempts via query, header, and body; OpenAPI-based
  structural guards.

### Milestone 3: Skills taxonomy and candidate profiles ✅ (2026-12-02)
- `GET/POST/PATCH /me/profile`; `GET/POST /me/profile/skills`, `PATCH/DELETE /me/profile/skills/{id}`;
  public `GET /skills?q=&category=&limit=`.
- Migration `5dd0bd9bb266`: `candidate_profiles.current_title`, `target_roles` (+ CHECK ≤ 10).
- `skills.json` (79 skills, 10 categories, 94 aliases) + `seed_skills` script; `CandidateFacts`.
- Tests (112 new): schema validation, vocabulary consistency, seeding idempotency, every alias
  resolves, LIKE-wildcard escaping, and a cross-user suite where a registered user *and* a guest
  try to read, update, or delete another user's profile and skills via ids, query params, and
  body fields.
- Education/experience *history* tables were not needed yet (scalar `education_level` and
  `years_experience` cover scoring). Revisit in M7 (resume extraction) if useful.

### Milestone 4: Job catalogue and seed data ✅ (2026-12-02)
- Public `GET /jobs`, `GET /jobs/{id}`; admin `GET/POST /admin/jobs`, `GET/PATCH /admin/jobs/{id}`.
- Migration `2346e151eb72`: `users.is_admin` (+ guest CHECK); `jobs.category`, `source` CHECK,
  `source_key` (unique), `external_url` (+ CHECKs), generated `search_vector` + GIN, 3 listing indexes.
- 62 sample jobs (fewer than the planned 100–200: quality and coverage over volume; 8 categories,
  every seniority, internships, 3 currencies). `make_admin` + `seed_jobs` scripts.
- Tests (122 new): schema/dataset validation, every filter, search (stemming, phrases,
  exclusions, hostile input, ranking), sorting incl. nulls-last, pagination completeness, labelling,
  privacy, admin authz (anon/user/guest/revoked), create/update validation, merged-state checks,
  skill-list replacement, deactivation, DB constraints, seed idempotency and update semantics.
- pytest now treats `SAWarning` and `UserWarning` as errors (that caught a seeding bug).

### Milestone 5: Recommendation engine v1 (rules + weighted scoring + explanations) ✅ (2026-12-02)
- Pure engine in `recommendations/engine/` (config, components, eligibility, explain, core,
  results, text); `CandidateFacts`/`JobFacts` moved to `app/shared/facts.py`.
- `GET /me/recommendations` (ranked page) and `GET /me/recommendations/{job_id}` (full breakdown).
- No schema changes.
- Tests (108 new): every component (incl. unknown paths), eligibility per stage, aggregation
  maths, unknown ≠ 0, potential, gaps and suggestions, context-awareness, deterministic ranking,
  wording ban, config validation/immutability, engine import purity; API ranking, filters,
  pagination, detail consistency, isolation, freshness after profile edits, guests, and three
  personas on the full sample dataset.

### Milestone 6: Semantic matching ✅ (2026-12-02)
- `app/shared/embeddings` (protocol, lazy offline `SentenceTransformerEmbedder`, provider with test
  override); `JobEmbedding` and `ProfileEmbedding` models + migration `29dfe9729700` (HNSW);
  hash-based reuse and refresh; `recommendations/semantic.py`; engine component `semantic`; `semantic`
  status in responses; `embed_jobs` CLI; `[semantic]` extra (sentence-transformers, torch).
- No "hashing fallback" in production: that would show a misleading semantic score. When the model
  is unavailable, the component is unknown and rules-only scoring applies.
- Tests (55 new): loader laziness/non-blocking/failure/dimension, offline failure for an uncached
  model, provider, text builders, semantic component maths/wording/eligibility independence,
  migration shape, reuse and refresh, cascades, per-user isolation, every fallback state, no
  vectors in responses, no text in logs; plus 2 opt-in real-model tests (semantics + performance).

### Milestone 7: Resume upload and extraction ✅ (2026-12-02)
- Endpoints: `PUT/GET/DELETE /me/resume`, `GET /me/resume/extraction`, `GET /me/resume/file`,
  `POST /me/resume/apply`, `DELETE /me` (account deletion). Migration `9d8f997d59d3` (`resumes`).
- New deps: python-multipart, pypdf, python-docx. Request size middleware; 413 and 415 error types.
- Tests (100 new): every validation layer and rejection code, extraction for both formats including
  tables, scanned PDF, the parser per field (including false-positive guards), storage traversal
  safety, replace/download/delete, apply semantics (create, no overwrite, atomic, validation),
  cross-user isolation, account deletion and guest purge removing files, orphan sweeper, no
  PII/content in logs or errors. Test files are generated in memory (`tests/resume_files.py`).
- Verified live: upload, download, a 7 MB request refused by the middleware, apply,
  recommendations, and account deletion (the stored file was removed).

### Milestone 8: Career path recommendations ✅ (2026-12-02)
- `backend/data/career_roles.json` (15 roles), `career_paths/` (catalog, pure engine `career-v1`,
  schemas, service, router). No migration: roles are file-backed reference data (§6.6).
- Endpoints: public `GET /career-roles`, `GET /career-roles/{slug}`; `GET /me/career-recommendations`,
  `GET /me/career-recommendations/{slug}`. `skills.service.names_by_slug` added.
- Tests (61 new):
  - Catalogue: required roles, skill slugs exist, references, alias collisions, learning plans
    cover core skills, invalid catalogues rejected.
  - Engine: one persona per stage, unknown ≠ 0 and unrated, monotonic skills, partial credit, gap
    order, potential, plan completion, alias/abbreviation matching, determinism, weights, wording
    ban, purity, immutability.
  - API: public catalogue, filters, pagination, 404/422, auth, profile required, personas,
    stepping stone, list/detail consistency, minimal guest profile, freshness after edits,
    per-user results.
  - Writing the catalogue tests found 4 learning plans that missed a core skill; those plans were
    fixed.

### Milestone 9: Frontend + saved jobs + feedback ✅ (2026-12-02)
- Backend support:
  - `saved_jobs` module, `recommendation_feedback`, migration `a7b5bbfd0b3b`.
  - `include_dismissed`/`dismissed` and `saved`/`feedback` on recommendations.
  - `CORS_ORIGINS` setting and middleware; `jobs.service.get_jobs_by_ids`.
- Backend tests (19 new): save/list/unsave, idempotency, inactive/unknown jobs, limit,
  unpublished stays listed, privacy across users and guests, DB unique constraint, feedback
  hide/unhide/change/validation, scores unchanged, account deletion cascades, CORS allow/deny.
- Frontend (`frontend/`, §6.8):
  - All screens: landing, auth, dashboard, profile, job matches + detail, career paths + detail,
    browse jobs + detail, saved jobs, resume, account. 27 Vitest tests.
  - ESLint, `tsc` and production build all clean (JS bundle 114 kB gzipped).
- Verified live (dev DB, real semantic model): 32/32 scripted API flow checks through the proxy,
  including file removal on account deletion. 21/21 headless-Edge UI checks, with screenshots
  reviewed for layout on desktop and mobile.

### Milestone 10: Polish and portfolio readiness ✅ (2026-12-02)
- **Security/reliability:** auth rate limiting, guest → account conversion, security headers,
  JSON 500s, request timeouts, error boundary; pip-audit and npm audit clean.
- **Career paths `career-v2`:** skill alternatives (fixes language-locked scoring) and a semantic
  component (rules-only scores unchanged); dataset updated.
- **Performance:** query-budget tests (no N+1 found); frontend code splitting (−17 % initial JS).
- **Frontend polish:** accessibility (skip link, focus, titles, labels), saved-jobs paging,
  resume "same as now", career alternatives, semantic badge.
- **Testing:** Playwright e2e suite (16 specs, isolated `_e2e` database, repeatable; also runnable
  against the Docker stack via `E2E_BASE_URL`).
- **Deployment:** API + nginx Dockerfiles, `docker-compose.prod.yml` (separate project, no
  published DB port, health checks, strict CSP). Verified live, including that rate limiting
  sees real client IPs through nginx.
- **Docs:** README rewritten (architecture diagram, screenshots, honest ML statement, env table),
  `docs/API.md`, `docs/PORTFOLIO.md`, `.env.example`, this file.
- **Deferred on purpose:** refresh tokens; Redis; CI workflow; pg_trgm (not needed at this
  size). See the README "Future improvements".
- **Final results (2026-12-02):** backend 764 passed, 2 skipped (both opt-in real-model tests
  also pass with `CAREERMATCH_REAL_MODEL=1`); frontend 33 Vitest tests; Playwright 16/16; ruff,
  format, ESLint, `tsc`, `alembic check` clean; production build OK; pip-audit and npm audit clean.

---

## 11. Glossary (beginner-friendly)

- **Modular monolith:** one app, organised into self-contained modules with clear boundaries.
- **Repository pattern:** a class whose only job is talking to the database, so business logic stays DB-agnostic and testable.
- **Migration (Alembic):** a versioned script that changes the DB schema, like git for your tables.
- **JWT:** a signed token the client sends with each request to prove who it is; the server checks the signature without a DB lookup.
- **Argon2:** a deliberately slow password-hashing algorithm, which makes stolen hashes very hard to crack.
- **Embedding:** a list of numbers representing the meaning of a text; similar meanings produce nearby vectors.
- **pgvector:** a Postgres extension that stores embeddings and finds the nearest ones quickly.
- **Cosine similarity:** a measure of how closely two vectors point in the same direction (1 = same meaning).
- **Data isolation:** guaranteeing each user can only reach their own rows.
