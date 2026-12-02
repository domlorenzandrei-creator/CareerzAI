# CareerMatch

A backend-first, AI-powered job and career recommendation engine: hybrid matching (eligibility
rules + weighted scoring + semantic similarity) with explainable scores, career path suggestions,
and resume extraction. Built with FastAPI, PostgreSQL 16 + pgvector, and SQLAlchemy 2. It runs
fully offline, with no paid APIs.

> **Status:** Milestones 8 (career path recommendations) and 9 (React frontend) complete. See
> [CLAUDE.md](CLAUDE.md) for the architecture, the schema (§6.0), security decisions (§6.5), and
> the milestone plan.

**What you can do in the app:** try it as a guest with one click, build a profile (or start from
a resume), get ranked job matches with a full score breakdown, discover career paths with a
learning plan, save jobs, tell the app which matches aren't relevant, and delete everything.

## Prerequisites

- Docker Desktop
- Python 3.13+ (developed and verified on 3.15)
- Node.js 20+ and npm (developed on Node 26 / npm 11), for the frontend

## Setup (Windows PowerShell)

```powershell
# 1. Configure environment
Copy-Item .env.example .env          # then set a real POSTGRES_PASSWORD (and the same value in DATABASE_URL)
# and a JWT_SECRET_KEY:
python -c "import secrets; print(secrets.token_urlsafe(64))"

# 2. Start PostgreSQL + pgvector (host port 55432, so it won't clash with a local Postgres on 5432)
docker compose up -d

# 3. Python environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "backend[dev,semantic]"   # ",semantic" adds the local language model (torch);
                                         # omit it for a lighter, rules-only install

# 4. Apply database migrations and load reference data (both safe to re-run)
alembic -c backend/alembic.ini upgrade head
python -m app.scripts.seed_jobs      # skill vocabulary + 62 sample jobs (+ their embeddings)
# The language model is used offline. If it isn't cached on this machine yet, download it once:
#   $env:EMBEDDING_ALLOW_DOWNLOAD="true"; python -m app.scripts.embed_jobs

# 5. Run the API (terminal 1)
uvicorn app.main:app --reload --app-dir backend

# 6. Run the frontend (terminal 2)
cd frontend
npm install
npm run dev                          # http://localhost:5173
```

- **App:** <http://localhost:5173>. The Vite dev server proxies `/api` to the API on port 8000, so
  the browser sees one origin and no CORS setup is needed. Click **Try the demo** for a guest
  session.
- **API docs:** <http://localhost:8000/docs>.
- **Port 5173 refused (`EACCES`) on Windows?** Hyper-V/Docker can reserve port ranges
  (`netsh interface ipv4 show excludedportrange protocol=tcp`). Use another port:
  `npm run dev -- --port 5700`. The proxy still works; CORS only matters if you also set
  `VITE_API_BASE_URL` (then add the new origin to `CORS_ORIGINS` in `.env`).
- **Production build:** `npm run build` writes static files to `frontend/dist/`
  (`npm run preview` serves them with the same `/api` proxy).

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/health` | Liveness: the API process is running |
| `GET /api/v1/health/db` | Readiness: database reachable, pgvector version (503 if the DB is down) |
| `POST /api/v1/auth/register` | Create an account (`email`, `password`: 8–128 chars) → 201 |
| `POST /api/v1/auth/login` | Exchange email + password for a JWT access token (60 min) |
| `POST /api/v1/auth/guest` | Start a guest session without signing up (token valid 24 h) |
| `GET /api/v1/me` | The current user 🔒 |
| `GET /api/v1/skills?q=&category=&limit=` | Search the shared skill vocabulary (names, slugs, aliases) |
| `POST /api/v1/me/profile` | Create my candidate profile (`career_stage` required) 🔒 |
| `GET /api/v1/me/profile` | My profile, including skills 🔒 |
| `PATCH /api/v1/me/profile` | Update only the fields sent; `null` clears optional fields 🔒 |
| `GET /api/v1/me/profile/skills` | List my skills 🔒 |
| `POST /api/v1/me/profile/skills` | Add a skill: `{"skill": "postgres", "proficiency": 4, "years_used": 2}` 🔒 |
| `PATCH /api/v1/me/profile/skills/{id}` | Change proficiency (1–5) or years 🔒 |
| `DELETE /api/v1/me/profile/skills/{id}` | Remove a skill 🔒 |
| `PUT /api/v1/me/resume` | Upload or replace my resume (multipart `file`, PDF/DOCX ≤ 5 MB) → metadata + suggestions 🔒 |
| `GET /api/v1/me/resume` | My resume's metadata and extraction status 🔒 |
| `GET /api/v1/me/resume/extraction` | Extracted suggestions to review 🔒 |
| `GET /api/v1/me/resume/file` | Download my resume 🔒 |
| `POST /api/v1/me/resume/apply` | Apply the values I approved to my profile 🔒 |
| `DELETE /api/v1/me/resume` | Delete my resume (file and extracted data) 🔒 |
| `DELETE /api/v1/me` | Delete my account and **all** my data, including the resume file 🔒 |
| `GET /api/v1/me/recommendations` | Jobs ranked for my profile (`limit`, `offset`, `include_ineligible`, `include_dismissed`, `min_score`, `category`, `work_mode`); each item has `saved` and `feedback` 🔒 |
| `GET /api/v1/me/recommendations/{job_id}` | Full score breakdown, gaps and suggestions for one job 🔒 |
| `PUT /api/v1/me/recommendations/{job_id}/feedback` | `{"verdict": "relevant" or "not_relevant", "reason"?}`; `not_relevant` hides the job from my list 🔒 |
| `DELETE /api/v1/me/recommendations/{job_id}/feedback` | Remove my feedback (un-hides the job) 🔒 |
| `GET /api/v1/me/saved-jobs` | My saved jobs, newest first (`limit`, `offset`) 🔒 |
| `PUT /api/v1/me/saved-jobs/{job_id}` | Save a job (201 new, 200 if already saved) 🔒 |
| `DELETE /api/v1/me/saved-jobs/{job_id}` | Un-save a job 🔒 |
| `GET /api/v1/career-roles` | Browse the career catalogue (`q`, `category`, `limit`, `offset`; public) |
| `GET /api/v1/career-roles/{slug}` | A career: responsibilities, skills, ways in, learning steps, certifications (public) |
| `GET /api/v1/me/career-recommendations` | Careers ranked by fit for my profile (`category`, `limit`, `offset`) 🔒 |
| `GET /api/v1/me/career-recommendations/{slug}` | Fit breakdown, strengths, skill gaps, learning plan and next steps for one career 🔒 |
| `GET /api/v1/jobs` | Browse/search active listings (public; see filters below) |
| `GET /api/v1/jobs/{id}` | Listing details (public) |
| `GET /api/v1/admin/jobs` | All listings incl. unpublished, same filters + `is_active` 🛡️ |
| `POST /api/v1/admin/jobs` | Create a listing 🛡️ |
| `GET /api/v1/admin/jobs/{id}` | Listing incl. admin fields 🛡️ |
| `PATCH /api/v1/admin/jobs/{id}` | Update; `{"is_active": false}` unpublishes 🛡️ |

🔒 = needs `Authorization: Bearer <token>`. In `/docs`, click **Authorize** and paste a token.
🛡️ = admin only. Grant with `python -m app.scripts.make_admin you@example.com` (there is no API for it).

### How recommendations work

Recommendations use only **your own** profile (from your token). They combine transparent rules
with a small **local** language model, and everything runs offline, with no paid or cloud AI
service. Each job gets three separate answers:

| Signal | Meaning |
|---|---|
| **Eligibility** | `eligible`, `stretch` (some gaps, e.g. a missing required skill or one seniority step up), or `ineligible` (a hard requirement clearly isn't met), with reasons |
| **Compatibility** (0–100) | How closely your profile matches what the listing asks for, now |
| **Potential** (0–100) | The compatibility you'd reach after learning the listed missing skills |

> These scores describe profile fit. They are **not** a prediction or probability of being hired.

Compatibility is a weighted average of ten components: skill coverage, skill depth, experience,
seniority, education, location, work mode, role relevance, salary and **semantic similarity**
(see below). The weights depend on your career stage. For example, education matters more for students, and role direction matters more
for career shifters.
- **Juniors aren't penalised for having no job history:** relevant skills count as project
  experience.
- **Missing profile information counts as unknown, not as a zero.** Its weight is shared out among
  what is known, and `data_completeness` shows how much of the score had data behind it.

Every detail response lists each component's score, weight and points contributed (they add up to
the total), plus strengths, skill gaps and concrete suggestions.

Example (real output: a teacher moving into backend development, on the sample job
"Junior Backend Engineer (Python)"):

```text
Strong match: 84/100 compatibility with this listing. A stretch: Missing 1 of 4 required skills: PostgreSQL.
  semantic        1.00 × 0.146 → +14.6   Your profile and this listing are closely related in meaning (text similarity 0.75).
  skills          0.60 × 0.229 → +13.8   You have 3 of 4 required skills (FastAPI, Python, REST APIs).
  role_relevance  1.00 × 0.125 → +12.5   Matches your target role 'Backend Engineer'.
  proficiency     1.00 × 0.104 → +10.4   3 of 3 matching skills are at the expected level.
  ...
  salary          unknown       →  +0.0   No salary expectation set.
Potential: 93/100 (after learning PostgreSQL and the nice-to-have skills). Rules-only score: 81.5.
Suggestions: Learn PostgreSQL: required for this role. · Add a desired salary …
```

### Career path recommendations

`GET /me/career-recommendations` compares your profile with **15 curated careers**: backend,
Python, API, frontend and full-stack development, data analysis, data engineering, data science,
ML engineering, AI application development, cybersecurity, cloud, DevOps, IT support and systems
administration. The catalogue lives in [`backend/data/career_roles.json`](backend/data/career_roles.json),
separate from the algorithm. Each role lists core skills with the level typically expected for a
first job, supporting and transferable skills, related roles, realistic ways in, learning steps,
certifications and topics.

The **career-fit score (0–100)** is a transparent, rule-based weighted average. It uses no LLM
and no trained model:

| Component | What it measures | student | fresh grad | shifter | experienced |
|---|---|---|---|---|---|
| Core skills | each core skill: at the expected level = 1, below = your level ÷ expected, missing = 0 | .40 | .40 | .35 | .35 |
| Supporting skills | share of the role's supporting skills you have | .10 | .10 | .10 | .15 |
| Your direction | your target roles: this career 1.0, a common route into it 0.6, a related career 0.5 | .25 | .25 | .25 | .15 |
| Field of study | typical for the career 1.0, otherwise 0.4 (never a blocker) | .25 | .20 | .05 | .05 |
| Related experience | current title is this career 1.0, a related one 0.7 | 0 | .05 | .05 | .25 |
| Transferable skills | e.g. customer service → IT support (3 of them = full credit) | 0 | 0 | .20 | .05 |

- **Missing information is unknown, never zero:** the component is left out and its weight is
  shared among the others. With no usable data at all, the career is shown as *not enough data*.
- **Potential** is the score with your core skill gaps closed.
- **Readiness** is *ready now* (at least 75 % of core skills at entry level), *building* (at least
  40 %) or *early stage*.
- **Realistic first steps:** careers that are rarely an entry point (e.g. ML engineer, DevOps)
  list *stepping stones*. If one of them fits you better, it is suggested as a first move.
- **Every result includes** strengths, skill gaps (foundation skills first), a learning plan
  showing the steps you've already covered, and next steps.
- It is a planning aid, **not** a hiring prediction.

### Saved jobs and feedback

- **Saved jobs:** bookmark any active listing. It stays in your list, marked *no longer listed*, if
  an admin later unpublishes it.
- **Feedback:** mark a recommended job *relevant* or *not relevant*, with an optional reason.
  - *Not relevant* hides the job from your matches (`include_dismissed=true` shows it again).
  - Feedback is stored for you only and **never changes any score**; nothing is retrained.
- Both are private to you and deleted with your account.

### Frontend

React 19 + TypeScript (strict) + Vite + Tailwind CSS 4, in [`frontend/`](frontend). It has a dark
"modern tech" design with responsive layouts. Dependencies are deliberately few: React Router for
routing, and no UI kit or data-fetching library.

| Screen | Route | Highlights |
|---|---|---|
| Landing | `/` | Value proposition, one-click guest demo, sign-up |
| Sign in / register | `/login`, `/register` | Inline validation, clear API errors, guest option |
| Dashboard | `/app` | Stats, top matches, top careers, profile strength |
| Profile | `/app/profile` | Create (blank or from an example persona) and edit; skills autocomplete with levels; completeness checklist |
| Job matches | `/app/recommendations[/:jobId]` | Eligibility, compatibility/potential, strengths, gaps, save, relevant / not relevant, full breakdown |
| Career paths | `/app/careers[/:slug]` | Fit, readiness, learning plan, stepping stones, career details |
| Browse jobs | `/app/jobs[/:jobId]` | Full-text search and filters kept in the URL, pagination |
| Saved jobs | `/app/saved` | Bookmarks, availability |
| Resume | `/app/resume` | Upload with progress, review (current → new values), selective apply, download, delete |
| Account | `/app/account` | Sign out, delete account and all data |

- **API access** goes through one client, [`src/api/client.ts`](frontend/src/api/client.ts), which
  handles the base URL, bearer token and error decoding.
  - Typed endpoint functions are in `src/api/endpoints.ts`.
  - Types mirroring the OpenAPI schemas are in `src/api/types.ts`.
  - Components never call `fetch`.
- **Sessions:** the access token is kept in `localStorage`, so a reload keeps you signed in.
  - Any 401, or the token's expiry time, signs you out with a notice.
  - Trade-off: scripts on the same origin could read the token. That's acceptable here because
    the app renders no untrusted HTML and tokens are short-lived.
- **Everything shown is real API data.**
  - The example personas on the profile page are saved to *your* profile through the normal API,
    and are fully editable.
  - Sample job listings are always labelled as synthetic.

### Semantic matching

The rules only see exact skills and words. A local sentence-embedding model
(`sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions, CPU, about 90 MB) also compares the
*meaning* of your profile with each listing. It catches related wording ("call-centre agent
resolving tickets" → IT support), equivalent terms, and transferable experience.

- **What is compared:**
  - **From your profile:** target roles, current title, headline, field of study, skills and
    summary.
  - **From the job:** its title, field, skills and description. Shared sample-listing boilerplate
    is removed.
- **How:** both texts become vectors. PostgreSQL (pgvector) computes their cosine similarity,
  which maps to a 0–1 component score. In the breakdown it appears as **"Semantic similarity"**,
  with the raw text similarity in its reason.
- **What it never does:** it never changes eligibility. It is one compatibility component, and
  like the rest it is not a hiring probability.
- **Fast after the first time:**
  - **Stored embeddings:** job and profile embeddings are stored with a fingerprint of the text,
    and are recomputed only when that text changes.
  - **Timings** (62 jobs): the first request takes about 0.7 s; later requests take about 0.04 s.
  - **Refreshing:** run `python -m app.scripts.embed_jobs` to (re)embed jobs ahead of time.
    Add `--force` to recompute all of them.
- **Never blocks, never breaks:**
  - **Startup:** the model loads in the background, so startup doesn't wait.
  - **Fallback:** until the model is ready, or if it's missing, disabled, or your profile has no
    text yet, scores are **rules-only**. The semantic weight is shared out among the other
    components; no made-up value is used.
  - **Status:** every response's `semantic.status` says which case applies (`available`,
    `warming_up`, `unavailable`, `disabled`, `no_profile_text`).
- **Privacy:** vectors and texts are never returned by the API or written to logs. Your profile
  vector is only used for your own requests, and it is deleted with your account.
- **Settings** (`.env`): `SEMANTIC_MATCHING_ENABLED`, `EMBEDDING_MODEL` (must produce 384-d
  vectors), `EMBEDDING_ALLOW_DOWNLOAD` (default `false` = offline), `EMBEDDING_WARMUP_ON_STARTUP`.

**Limitations:**
- **Built for English:** the model is a small English one, so other languages and very long
  texts (beyond about 256 tokens) are handled less well.
- **Calibrated on the sample data:** the similarity-to-score mapping (0.40 → 0, 0.75 → 1) was set
  on this sample catalogue. Changing the model needs recalibration and re-embedding.
- **Scored in memory:** all active jobs (up to 2,000) are scored in memory. The vector index is
  in place for nearest-neighbour pre-filtering at larger scale, but nothing uses it yet.

### Resume upload

Upload a resume to get **suggestions** for your profile. Nothing is added to your profile until
you review the suggestions and apply the values you choose.

```powershell
$h = @{ Authorization = "Bearer $token" }
# Upload (curl.exe ships with Windows; the type must be exact)
curl.exe -X PUT http://localhost:8000/api/v1/me/resume -H "Authorization: Bearer $token" `
  -F "file=@C:\path\to\cv.pdf;type=application/pdf"
# Review: GET /api/v1/me/resume/extraction, then apply what you approve:
$body = @{ career_stage = "fresh_graduate"; profile = @{ current_title = "Backend Developer" };
           skills = @(@{ skill = "python"; proficiency = 3 }) } | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Post http://localhost:8000/api/v1/me/resume/apply -Headers $h `
  -ContentType application/json -Body $body
```

- **Formats:** text-based **PDF** and **DOCX**, up to 5 MB and 30 pages. Text is extracted
  locally. Nothing is sent to any external service or AI, and there is **no OCR**: scanned PDFs
  are stored with status `no_text`.
- **Rejected uploads** get clear errors:
  - empty file (422 `empty_file`);
  - too large (413);
  - wrong extension (415 `unsupported_file_type`);
  - declared type doesn't match the extension (415 `mime_type_mismatch`);
  - content isn't really a PDF/DOCX (422 `invalid_file_content`);
  - broken file (422 `malformed_file`);
  - password-protected PDF (422 `encrypted_pdf`);
  - macro-enabled Word file (422 `macro_enabled_document`).
- **Suggestions** (each with a confidence level): name, contact details, job titles, skills
  (matched against the skill vocabulary, with aliases), education level and field, years of
  experience (stated, or estimated from date ranges), and summary.
  `draft_apply_payload` is a ready-to-edit starting point. It contains only the more confident
  values, and never your name or contact details, which are shown for review only.
- **Applying** (`POST /me/resume/apply`):
  - **Only what you send is changed.** Existing skills are never modified (new ones are added),
    and everything happens in one step: on any error, nothing changes.
  - **First time:** `career_stage` is required only if you don't have a profile yet.
- **Uploading again replaces** your resume and deletes the old file. Deleting your resume or your
  account removes the file from disk.
- **Storage:** files are kept privately in `RESUME_STORAGE_DIR` (default `./var/resumes`,
  git-ignored, never served by the app) under random server-generated names. Settings:
  `RESUME_MAX_BYTES`, `RESUME_MAX_PDF_PAGES`, `MAX_REQUEST_BYTES`.
- **Maintenance:** `python -m app.scripts.cleanup_resume_files [--dry-run]` deletes stored files
  that no longer belong to any resume (for example after a crash).

**Limitations:**
- **Layout-sensitive extraction:** it works best on simple, single-column resumes. Multi-column
  layouts and tables can scramble the reading order.
- **Rules, not understanding:** the rules recognise common English headings and degree names, so
  unusual wording may be missed.
- **Years of experience** estimated from dates count all listed roles, including unrelated ones.
- **No OCR,** no legacy `.doc`, and no password-protected or AES-encrypted PDFs.
- **Scanning:** there is no antivirus scan. Files are never executed or served inline, but a
  production deployment should add one.

### Job listings

> ⚠️ The seeded jobs are **synthetic samples** with fictional companies. They are not real job
> openings. Every listing says so in `source`, `is_sample`, and `listing_notice`. Real
> listings added by an admin use `source: "external"` and must link to the original posting.

Filters for `GET /api/v1/jobs` (all optional, combinable):

| Param | Example | Notes |
|---|---|---|
| `q` | `q=python api -senior` | Full-text: stemming, `"phrases"`, `-exclusions`; sorts by relevance |
| `category` | `category=data&category=ai_ml` | backend, frontend, fullstack, data, ai_ml, cybersecurity, cloud_devops, it_support |
| `work_mode`, `employment_type`, `seniority` | `work_mode=remote` | Repeatable |
| `skills` | `skills=python&skills=postgres` | Job must list **all**; aliases accepted |
| `location`, `company` | `location=manila` | Case-insensitive contains |
| `source` | `source=external` | `sample` or `external` |
| `max_years_experience` | `max_years_experience=2` | Jobs requiring at most N years |
| `min_salary` + `currency` | `min_salary=50000&currency=PHP` | Monthly amounts |
| `sort` | `sort=salary_high` | relevance, newest, oldest, salary_high, salary_low, title |
| `limit`, `offset` | `limit=20&offset=40` | Response: `{items, total, limit, offset, notice}` |

Profile fields: `career_stage` (`student`, `fresh_graduate`, `career_shifter`, `experienced`),
`headline`, `summary`, `current_title`, `target_roles` (≤ 10), `years_experience`,
`education_level`, `field_of_study`, `location`, `preferred_work_mode` (`onsite`, `hybrid`,
`remote`, or null for no preference), `desired_salary_min` + `salary_currency` (ISO code).
Proficiency: 1 beginner · 2 elementary · 3 intermediate · 4 advanced · 5 expert.

```powershell
# Example (PowerShell)
$body = @{ email = "ada@example.com"; password = "correct-horse-battery" } | ConvertTo-Json
Invoke-RestMethod -Method Post http://localhost:8000/api/v1/auth/register -ContentType application/json -Body $body
$token = (Invoke-RestMethod -Method Post http://localhost:8000/api/v1/auth/login -ContentType application/json -Body $body).access_token
Invoke-RestMethod http://localhost:8000/api/v1/me -Headers @{ Authorization = "Bearer $token" }
```

Errors are JSON: `{"detail": "...", "code": "invalid_credentials"}`. Expired guest accounts (and
their data) are removed with `python -m app.scripts.purge_guests`.

### Security at a glance

- Passwords hashed with **Argon2id** and never returned, logged, or echoed in validation errors.
- Identity comes **only** from the verified token. No endpoint accepts a user id, and automated
  tests enforce this for every route.
- Deleted, deactivated, or expired-guest accounts lose access immediately.
- Login failures don't reveal whether an email is registered.
- Resumes are reachable only through `/me/resume`, using the identity from your token. Files are
  never exposed by path, filenames are never trusted, and resume contents never appear in logs
  or error messages.
- Another user's profile or skill entries can't be read or changed. Their ids answer exactly
  like non-existent ones (404), and owner fields in request bodies are rejected (422).

## Database schema

Twelve tables, all with UUID primary keys and `created_at`/`updated_at` timestamps:

- `users`: registered accounts or temporary guests (the database enforces one or the other)
- `candidate_profiles` and `profile_skills`: a user's career profile and skills (user-owned, deleted with the user)
- `skills` and `skill_aliases`: the shared skill vocabulary (e.g. "postgres" → PostgreSQL)
- `jobs` and `job_skills`: the job catalogue with required and nice-to-have skills
- `job_embeddings` and `profile_embeddings`: cached 384-d semantic vectors (pgvector, HNSW index on
  jobs) with a content fingerprint; never exposed through the API
- `resumes`: one per user, with file metadata, extraction status and the suggestions. The file
  itself lives in private storage; extracted raw text isn't stored.
- `saved_jobs` and `recommendation_feedback`: a user's bookmarks and match verdicts (user-owned,
  one row per user and job, deleted with the user or the job)

Career roles are not a table. They are versioned reference data in `backend/data/career_roles.json`,
validated when loaded.

Migrations live in `backend/alembic/versions/`. After changing a model:

```powershell
alembic -c backend/alembic.ini revision --autogenerate -m "describe change"   # then review the file
alembic -c backend/alembic.ini upgrade head
alembic -c backend/alembic.ini check      # confirms models and migrations agree
```

## Tests and linting

```powershell
pytest backend                       # all tests (integration tests need the Docker DB running)
pytest backend -m "not integration"  # unit tests only, no database needed
pytest backend --cov=app             # with coverage
$env:CAREERMATCH_REAL_MODEL="1"; pytest backend -k real_model -s   # opt-in: real cached model
ruff check backend; ruff format backend

cd frontend
npm test                             # Vitest + Testing Library (API mocked at the fetch boundary)
npm run lint                         # ESLint (typescript-eslint, react-hooks)
npm run build                        # type-check + production build
```

Integration tests use a separate `careermatch_test` database on the same Docker server. It is
created and migrated automatically; your development data is never touched.

## Known limitations

- **Sample data:** the job catalogue is synthetic, so matching is shown on demo listings only. The
  career catalogue is hand-curated (15 roles) and reflects common paths, not labour-market
  statistics.
- **Rules, not learning:** career fit and job scores come from transparent rules and a fixed local
  embedding model. Feedback hides matches but doesn't change scoring.
- **Career fit doesn't use semantic similarity** (only job matching does). Related wording in your
  summary doesn't count toward a career unless it appears in your skills, target roles or titles.
- **Sessions:**
  - There are no refresh tokens: registered sessions end after 60 minutes.
  - Guest data isn't carried over when a guest registers.
- **Other gaps:** English only, no OCR for scanned resumes, and no rate limiting yet (see the M10
  backlog).
- **No browser end-to-end tests in the repo:**
  - The main flows were checked by a one-off script driving a real browser against the running
    stack. That script isn't part of the repository.
  - API and component behaviour are covered by the backend and frontend test suites.
