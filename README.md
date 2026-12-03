# CareerzAI

**Explainable job and career matching: a FastAPI + PostgreSQL backend with a React frontend.**
CareerzAI compares a candidate's skills, experience and goals with job listings and career
paths, and shows exactly *why* each one fits, what's missing, and how to close the gap. It runs
fully offline: no paid APIs and no external LLM.

![Dashboard](docs/screenshots/dashboard.png)

> **Honest by design:** the job catalogue is **synthetic sample data** from fictional companies;
> scores describe how well a profile matches what a listing or career asks for and are **never**
> a prediction or probability of being hired; recommendations come from transparent rules plus
> a pre-trained local text-embedding model. **No machine-learning model was trained** for this
> project.

## Contents

[Overview](#overview) · [Features](#features) · [Tech stack](#tech-stack) ·
[Architecture](#architecture) · [How matching works](#how-job-matching-works) ·
[Career paths](#how-career-path-recommendations-work) · [Database](#database) ·
[Screenshots](#screenshots) · [Getting started](#getting-started) · [Testing](#testing) ·
[Docker](#production-style-docker-stack) · [API](#api) · [Security](#security) ·
[Performance](#performance) · [Limitations](#known-limitations) · [Future work](#future-improvements)

## Overview

**Problem.** Job boards rank by keywords and rarely explain anything. Students, fresh graduates
and career shifters in particular can't tell *why* a role fits, which requirements are hard
blockers, or what to learn next. Black-box "match scores" also invite the misleading reading that
they predict hiring.

**Objectives.**

1. Rank job listings for a profile with a score that can be fully explained: every component,
   its weight and its contribution.
2. Treat career stages differently: students aren't penalised for having no job history, and
   career shifters get credit for transferable skills.
3. Suggest career paths with realistic first steps and a learning plan.
4. Let people start from their resume while staying in control of what changes.
5. Protect personal data with strict per-user isolation, private file storage and full deletion.
6. Ship it as a well-tested, documented, maintainable backend-first portfolio project.

## Features

- **Hybrid job matching:** hard eligibility rules (*eligible / stretch / ineligible*), a 10-part
  weighted compatibility score that depends on career stage, a *potential* score (fit after
  closing skill gaps), and local semantic similarity.
- **Explainable everything:** per-component scores, weights and points (they add up to the
  total), strengths, skill gaps, suggestions, and how much of the score had data behind it.
- **Career paths:** 15 curated careers ranked by fit, with readiness, a personalised learning plan,
  skill alternatives (any backend language counts for Backend Developer) and stepping-stone roles
  (e.g. "Backend Developer first" for an aspiring ML engineer).
- **Resume extraction:** PDF/DOCX upload, local text extraction, rule-based suggestions with
  confidence levels, and a review screen where each change is approved individually.
- **Guest demo → account:** try everything without signing up, then convert the guest session
  into an account without losing anything.
- **Saved jobs and feedback:** bookmarks, and "not relevant" feedback that hides a match (and never
  changes scores).
- **Privacy:** identity only from the token, 404s for other users' data, account deletion that
  removes files too.

## Tech stack

| Layer | Choice |
|---|---|
| API | Python 3.15, **FastAPI**, Pydantic v2, synchronous **SQLAlchemy 2** |
| Database | **PostgreSQL 16 + pgvector** (Docker), **Alembic** migrations, full-text search (tsvector + GIN), exact cosine similarity in SQL |
| Auth | JWT (PyJWT, HS256, pinned algorithm), **Argon2id** password hashing, in-memory rate limiting |
| Semantic matching | `sentence-transformers/all-MiniLM-L6-v2`, local and CPU-only, loaded lazily in the background |
| Resume parsing | pypdf, python-docx, rule-based extraction |
| Frontend | **React 19 + TypeScript** (strict), Vite, Tailwind CSS 4, React Router; no UI kit |
| Testing | pytest (unit + integration on a real Postgres), Vitest + Testing Library, **Playwright** end-to-end |
| Tooling | ruff, ESLint (typescript-eslint, react-hooks), Docker Compose, nginx |

## Architecture

```mermaid
flowchart LR
    B[Browser<br/>React SPA] -->|/api, same origin| N[Vite dev proxy<br/>or nginx]
    N --> A[FastAPI app]
    subgraph A[FastAPI modular monolith]
        R[routers] --> S[services]
        S --> RP[repositories]
        S --> E[pure engines<br/>jobs + careers]
        S --> M[local embedding model]
    end
    RP --> P[(PostgreSQL 16<br/>+ pgvector)]
    S --> F[(private resume<br/>storage)]
    D[[career_roles.json<br/>skills.json · jobs.json]] --> S
```

- **Modular monolith:** one deployable app split into domain modules (auth, users, profiles,
  skills, jobs, recommendations, career_paths, saved_jobs, resumes, health). Modules are layered
  `router → service → repository → models` and only call each other's *services*.
- **Pure engines:** the job and career scoring engines are plain Python over immutable
  dataclasses, with no database, HTTP or Pydantic imports (enforced by tests). That keeps them
  deterministic and unit-testable with hand-written inputs.
- **Semantic signals are computed outside the engines** and passed in as numbers. When the model
  isn't ready, scoring falls back to rules only, with a visible status, and never fails.
- **Frontend:** one API client (token, errors, timeouts), typed endpoint functions, route-level
  code splitting, and a session that ends cleanly on expiry or a 401.

More detail: [docs/PORTFOLIO.md](docs/PORTFOLIO.md) (design rationale and trade-offs),
[docs/API.md](docs/API.md) (endpoints) and [DESIGN.md](DESIGN.md) (the interface's design system).

## How job matching works

Each active listing gets three separate answers, computed from **your own** profile only:

| Signal | Meaning |
|---|---|
| **Eligibility** | `eligible`, `stretch` (some gaps, e.g. one missing required skill or one seniority step up) or `ineligible` (a hard requirement clearly isn't met), with reasons |
| **Compatibility** 0–100 | Weighted average of 10 components: skill coverage, skill depth, experience, seniority, education, location, work mode, role relevance, salary, semantic similarity |
| **Potential** 0–100 | Compatibility after learning the listed missing skills |

- **Stage-aware weights:** education counts more for students, experience more for experienced
  professionals, and role direction more for career shifters. Juniors' relevant skills count as
  project experience.
- **Unknown ≠ zero:** a component without data is left out and its weight is shared out over the
  rest; `data_completeness` reports how much of the score had data behind it.
- **Semantic similarity** is one component, and it never decides eligibility. pgvector computes the
  exact cosine similarity between the profile and every listing being scored. There is no
  nearest-neighbour retrieval step: all active listings are scored.

## How career-path recommendations work

The 15 careers live in [`backend/data/career_roles.json`](backend/data/career_roles.json), separate
from the algorithm. The file is validated when loaded, and tests check every skill reference.
Each role has core skills with the level typically expected for a first job (some with accepted
alternatives), supporting and transferable skills, related roles, stepping stones, ways in,
learning steps, certifications and topics.

**Career fit (0–100)** is a weighted average of seven components (`career-v2`):

| Component | Scoring | student | fresh grad | shifter | experienced |
|---|---|---|---|---|---|
| Core skills | each: at the expected level = 1, below = your level ÷ expected, missing = 0; the best alternative held counts | .36 | .36 | .315 | .315 |
| Supporting skills | share held | .09 | .09 | .09 | .135 |
| Your direction | target role = 1, a common route into it .6, related .5 | .225 | .225 | .225 | .135 |
| Field of study | typical for the career 1, otherwise .4 (never a blocker) | .225 | .18 | .045 | .045 |
| Related experience | current title is this career 1, related .7 | 0 | .045 | .045 | .225 |
| Transferable skills | e.g. customer service → IT support | 0 | 0 | .18 | .045 |
| Semantic similarity | profile vs career description (local model) | .10 | .10 | .10 | .10 |

- **Rules-only fallback:** the rule weights are the original `career-v1` weights scaled by 0.9.
  When the model is unavailable, scores are exactly the rules-only scores.
- **Missing information** is unknown, never zero. A profile with no usable data shows *not
  enough data*.
- **Output:** fit and *potential* (core gaps closed), *readiness* (ready now ≥ 75 % of core
  skills at entry level, building ≥ 40 %, early stage), strengths, gaps (foundation skills
  first, with alternatives), a learning plan that marks the steps you've covered, next steps,
  and a better-fitting **stepping stone** for careers that are rarely an entry point.

### What is rule-based, semantic, or ML?

| Part | Technique |
|---|---|
| Eligibility, job compatibility (9 of 10 components), career fit (6 of 7), resume extraction | **Hand-written, deterministic rules** (tested; same input → same output) |
| Semantic similarity (job and career) | **Pre-trained** sentence-embedding model used as-is (inference only), cosine similarity |
| Machine learning *training* | **None.** No model was trained or fine-tuned, and feedback isn't used to retrain anything |

## Database

Twelve application tables, all with UUID keys and timezone-aware timestamps:

- `users`: registered or guest (CHECK-enforced). `candidate_profiles`, `profile_skills`: the
  candidate.
- `skills`, `skill_aliases`: shared vocabulary ("postgres" → PostgreSQL).
- `jobs`, `job_skills`: catalogue with a generated full-text `search_vector`.
- `job_embeddings`, `profile_embeddings`: 384-d pgvector columns with content hashes. Job vectors
  have an HNSW index for future use; current queries don't rely on it.
- `resumes`: file metadata and suggestions (raw text isn't stored). `saved_jobs`,
  `recommendation_feedback`.

Every user-owned table cascades from `users`, so deleting an account removes everything, and
every foreign key is indexed (both tested).

## Screenshots

| | |
|---|---|
| ![Landing](docs/screenshots/landing.png) | ![Job matches](docs/screenshots/job-matches.png) |
| Landing page with one-click guest demo | Ranked job matches with eligibility, gaps and feedback |
| ![Score breakdown](docs/screenshots/score-breakdown.png) | ![Career path](docs/screenshots/career-path.png) |
| Every point of the score explained | Career fit, learning plan and a realistic first step |
| ![Resume review](docs/screenshots/resume-review.png) | ![Mobile](docs/screenshots/mobile-careers.png) |
| Resume suggestions reviewed one by one (synthetic resume) | Responsive layout |

Screenshots show a guest session with the built-in example persona and the synthetic catalogue.

## Getting started

**Prerequisites:** Docker Desktop, Python 3.13+ (developed on 3.15), Node.js 20+ (developed on 26).

```powershell
git clone https://github.com/domlorenzandrei-creator/CareerMatch.git
cd CareerMatch

# 1. Configuration
Copy-Item .env.example .env       # set POSTGRES_PASSWORD (same value inside DATABASE_URL) and JWT_SECRET_KEY:
python -c "import secrets; print(secrets.token_urlsafe(64))"

# 2. Database (PostgreSQL 16 + pgvector in Docker, host port 55432)
docker compose up -d

# 3. Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "backend[dev,semantic]"    # drop ",semantic" for a lighter rules-only install
alembic -c backend/alembic.ini upgrade head
python -m app.scripts.seed_jobs           # skill vocabulary + 62 sample jobs (+ embeddings); safe to re-run
# The model is used offline; to download it once:  $env:EMBEDDING_ALLOW_DOWNLOAD="true"; python -m app.scripts.embed_jobs
uvicorn app.main:app --reload --app-dir backend      # API: http://localhost:8000/docs

# 4. Frontend (second terminal)
cd frontend
npm install
npm run dev                               # http://localhost:5173 → click "Try the demo"
```

On macOS/Linux use `source .venv/bin/activate` and `cp` instead of `Copy-Item`.

The project was renamed to CareerzAI; the repository, database and container names still use the
original `careermatch`.

**Windows: port 5173 refused (`EACCES`)?** Hyper-V/Docker can reserve port ranges
(`netsh interface ipv4 show excludedportrange protocol=tcp`). Use another port:
`npm run dev -- --port 5700`. The `/api` proxy keeps working.

### Environment variables

Backend settings are read from `.env` (see [.env.example](.env.example)); real environment
variables take priority.

| Variable | Default | Purpose |
|---|---|---|
| `POSTGRES_PASSWORD`, `DATABASE_URL` | none (required) | Docker database password and the SQLAlchemy URL (`postgresql+psycopg://…@localhost:55432/careermatch`) |
| `JWT_SECRET_KEY` | none (required, ≥ 32 chars) | Token signing key |
| `ACCESS_TOKEN_EXPIRE_MINUTES`, `GUEST_SESSION_HOURS` | 60, 24 | Session lengths |
| `SEMANTIC_MATCHING_ENABLED`, `EMBEDDING_MODEL`, `EMBEDDING_ALLOW_DOWNLOAD`, `EMBEDDING_WARMUP_ON_STARTUP` | true, MiniLM-L6-v2, false, true | Local semantic model |
| `RESUME_STORAGE_DIR`, `RESUME_MAX_BYTES`, `RESUME_MAX_PDF_PAGES`, `MAX_REQUEST_BYTES` | `./var/resumes`, 5 MB, 30, 6 MB | Private resume storage and limits |
| `RATE_LIMIT_ENABLED`, `RATE_LIMIT_LOGIN_PER_MINUTE`, `RATE_LIMIT_REGISTER_PER_HOUR`, `RATE_LIMIT_GUEST_PER_HOUR` | true, 10, 20, 30 | Abuse protection per client address |
| `CORS_ORIGINS` | `["http://localhost:5173","http://127.0.0.1:5173"]` | Only needed when the browser calls the API on another origin |
| `VITE_API_BASE_URL` (`frontend/.env`) | empty | Call the API directly instead of through the dev proxy |

### Seeding and maintenance

```powershell
python -m app.scripts.seed_jobs            # skills + sample jobs (idempotent, never deletes)
python -m app.scripts.embed_jobs [--force] # (re)embed jobs whose text changed
python -m app.scripts.make_admin EMAIL     # grant catalogue admin (--revoke to remove)
python -m app.scripts.purge_guests         # delete expired guests and their data/files
python -m app.scripts.cleanup_resume_files [--dry-run]   # remove orphaned resume files
```

## Testing

```powershell
# Backend: unit + integration (real PostgreSQL; uses a separate careermatch_test database)
pytest backend
pytest backend -m "not integration"        # unit tests only, no database
pytest backend --cov=app
$env:CAREERMATCH_REAL_MODEL="1"; pytest backend -k real_model   # opt-in: real local model
ruff check backend; ruff format --check backend
alembic -c backend/alembic.ini check       # models and migrations agree

# Frontend
cd frontend
npm test                                   # Vitest + Testing Library (API mocked at fetch)
npm run lint; npm run typecheck; npm run build

# End-to-end (Playwright, real browser → React → FastAPI → PostgreSQL)
npm run e2e
```

**End-to-end suite** ([frontend/e2e](frontend/e2e)). It covers the guest demo, registration and
sign-in, guest-to-account conversion, profile and skills, job browsing and filters, matches and
score breakdowns, feedback, saved jobs, career paths, resume upload/review/apply/download/delete,
and account deletion including removal of the stored file.

- **Isolated data:** Playwright starts its own API on port 8100, using a dedicated
  `careermatch_e2e` database (created, migrated, seeded and reset every run), and its own Vite
  server on port 5800. Your development data is never touched.
- **Requirements:** the Docker database running and the backend venv installed.
- **Browser:** the installed Microsoft Edge by default (`E2E_CHANNEL=chrome` to use Chrome, or
  `E2E_CHANNEL=` after `npx playwright install chromium`).
- **Testing a running deployment:** `$env:E2E_BASE_URL="http://localhost:8080"; npm run e2e`.
  Rate limiting is on there, so space out repeated runs.

## Production-style Docker stack

```powershell
docker compose -p careermatch-prod -f docker-compose.yml -f docker-compose.prod.yml up -d --build
# → http://localhost:8080
```

- **Services:** `db` (pgvector, port not published), `api` (non-root, migrates on start, seeds the
  sample catalogue when `SEED_SAMPLE_DATA=true`) and `web` (nginx with the built SPA, `/api`
  proxy, strict Content-Security-Policy and security headers). All three have health checks.
- **Isolation from development:** it runs as a **separate project** with its own volumes, so it
  never touches your development database. Secrets come from `.env`.
- **Semantic model:** the default image is rules-only (smaller). Build with
  `$env:INSTALL_SEMANTIC="true"` for the local model, and set `EMBEDDING_ALLOW_DOWNLOAD=true` once
  to fill the model cache volume.
- **Not production-ready as is:** add TLS, backups, monitoring, a shared rate-limit store and
  malware scanning for uploads before handling real users' data.

## API

Interactive docs at <http://localhost:8000/docs>. Endpoint overview, filters, error codes and
examples: [docs/API.md](docs/API.md).

## Security

- **Authentication:**
  - Argon2id password hashes.
  - JWTs with a pinned algorithm and required claims.
  - The user is re-loaded on every request, so deleted, disabled or expired accounts lose access
    immediately.
  - The same answer (and similar timing) for an unknown email and a wrong password.
  - Rate limits on login, registration and guest creation.
- **Isolation:**
  - Identity comes only from the token.
  - Structural tests fail if any route accepts a `user_id`, or if a non-public route works
    without a token.
  - Cross-user tests for every user-owned resource; other users' ids answer 404.
- **Resumes:**
  - Validation in layers: size, extension, declared type, file signature, structure,
    encryption, macros, zip-bomb limits.
  - Random server-side filenames in private storage, and path checks on every access.
  - Downloads use a fixed filename with `nosniff` and `no-store`.
  - No content or personal data in logs or errors.
  - Orphan sweeper for leftover files.
- **Responses:**
  - Security headers on every response, and `no-store` on personal data.
  - JSON 500s without internal details.
  - Validation errors never echo submitted values.
- **Token storage:** the frontend keeps the short-lived access token in `localStorage`.
  - Trade-off: any script on the page could read it.
  - Mitigations: the app renders no untrusted HTML, and the production nginx config sends a
    strict CSP (`script-src 'self'`, `connect-src 'self'`).
  - Why not cookies: an httpOnly cookie would need CSRF protection and more moving parts, which
    isn't justified for this project's scope.
- **Not done:** no malware scanning of uploads, no refresh-token revocation, and an in-memory
  rate limiter (single process). This hasn't had a professional security audit.

## Performance

These are local measurements on one development machine with the sample data. They are **not**
production benchmarks, and no load testing has been done.

- **Recommendations:** with the real model, on the 62 sample jobs:
  - the first request, which embeds everything, took about 0.7 s;
  - repeat requests took about 0.04 s (stored vectors are reused);
  - career fit embeds the 15 role descriptions once per process.
- **Query budgets:** a test asserts SQL statement counts per endpoint (e.g. 3 for a 50-job page,
  ≤ 14 for a full recommendation run with semantic lookups). It also checks that counts don't
  grow with page size, which guards against N+1 queries.
- **Frontend:** route-level code splitting reduced the initial JavaScript from 113.7 kB to
  about 95 kB gzipped. Each signed-in screen is a separate chunk of at most 6 kB.

## Known limitations

- **Synthetic jobs and a hand-curated career catalogue:** good for demonstrating the method, not
  labour-market data.
- **Rules plus a small pre-trained English model:**
  - wording outside the vocabulary and very long texts are handled less well;
  - the similarity thresholds were calibrated on sample data.
- **Resume extraction is rule-based:** it works best on simple single-column resumes. There is
  no OCR, and legacy `.doc` isn't supported.
- **Sessions:** no refresh tokens, so registered sessions last 60 minutes and then you sign in
  again.
- **Single-process assumptions:** the in-memory rate limiter and the model cache live in one
  process. Scoring loads all active jobs (up to 2,000) into memory; the vector index is ready
  for nearest-neighbour pre-filtering at larger scale, but nothing uses it yet.

## Future improvements

- **Scale:** pre-filter jobs with the HNSW vector index; Redis-backed rate limiting.
- **Security:** refresh tokens with revocation, plus malware scanning for uploads.
- **Data:** an admin UI for the job catalogue and career roles; import of real listings (with
  links to the originals).
- **Operations:** CI (ruff, pytest, Vitest, Playwright) on pull requests, scheduled guest purge,
  backups.
- **Learning from feedback:** an *evaluated* ranking model trained on real feedback, once real
  feedback exists. Until then, feedback stays a filter.

---

Built as a backend-focused portfolio project. The bundled Inter and JetBrains Mono fonts are
licensed under the SIL Open Font License ([licence texts](frontend/public/fonts)).
