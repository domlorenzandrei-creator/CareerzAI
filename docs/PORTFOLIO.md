# CareerzAI: portfolio and interview notes

Notes for presenting CareerzAI to recruiters and interviewers: what it is, what's worth
highlighting, the questions to expect, and honest answers. All numbers here were measured in
this repository; nothing describes real users or production traffic, because there are none.

## One-paragraph description

> CareerzAI is a backend-focused job and career recommendation platform built with FastAPI,
> PostgreSQL (pgvector) and SQLAlchemy, with a React + TypeScript frontend. It ranks job listings
> and career paths for a candidate profile using hard eligibility rules, a career-stage-aware
> weighted score and local semantic similarity, and explains every score component by
> component. It includes JWT authentication with guest sessions, strict per-user data isolation,
> secure resume upload with rule-based extraction, and an automated test suite (pytest
> unit/integration on a real database, Vitest, and Playwright end-to-end). It runs fully offline
> with no paid APIs.

**Short version (resume bullet):** Built an explainable job/career recommendation API (FastAPI,
PostgreSQL + pgvector, SQLAlchemy/Alembic) with JWT auth, per-user isolation, secure file
uploads and local semantic matching; 760+ automated backend tests plus frontend (Vitest) and
Playwright end-to-end suites.

## Strongest technical points

1. **Explainable hybrid scoring:**
   - eligibility rules, a weighted compatibility score and a "potential" score are kept separate;
   - contributions provably add up to the total (tested);
   - unknown data is excluded and its weight redistributed, never counted as zero.
2. **Pure, deterministic engines:** the job and career engines have no DB or HTTP imports
   (enforced by an AST test), so they are unit-tested with hand-written scenarios and ranking is
   a total order.
3. **Data isolation by construction:**
   - identity only from the token, and every user-owned query takes `user_id`;
   - OpenAPI-driven structural tests fail if any route accepts a user id or works without auth;
   - cross-user tests for every resource.
4. **Defensive file handling:** layered resume validation, random storage keys with path checks,
   no raw text stored, and deletion that removes files after the DB commit (plus an orphan
   sweeper).
5. **Database design:**
   - CHECK constraints for business rules (e.g. guest *xor* registered, salary pairs);
   - every FK indexed and cascade rules in the DB (both tested);
   - a generated tsvector for full-text search, and pgvector columns for exact cosine similarity
     (an HNSW index exists for later, but nothing queries through it yet);
   - reviewed Alembic migrations with a downgrade/upgrade round-trip test.
6. **Semantic matching that degrades gracefully:**
   - the local model loads in a background thread, so requests never wait for it;
   - vectors are cached by content hash, and similarity is computed in PostgreSQL;
   - rules-only fallback with a visible status.
7. **Testing at every level:**
   - real-Postgres integration tests in rolled-back transactions;
   - query-budget tests against N+1 regressions;
   - Playwright end-to-end tests on an isolated `_e2e` database that's reset every run.
8. **Security hygiene:**
   - Argon2id with timing-equalised login;
   - pinned JWT algorithm and a per-request user re-check;
   - rate limiting, security headers and a CSP in the nginx config;
   - no input echo in 422s, and log hygiene tests.

## Likely questions, with honest answers

**Why a modular monolith instead of microservices?**
One deployable app is simpler to build, test and run. The module boundaries (routers → services
→ repositories, and modules calling only each other's services) keep it organised enough to
split later if a real need appeared.

**Why synchronous SQLAlchemy with an async framework?**
FastAPI runs `def` endpoints in a thread pool, which is plenty at this scale. Sync code is
simpler to reason about and test, and the CPU-heavy work (embeddings, PDF parsing) wouldn't
benefit from `async` anyway.

**Is this "AI"? Did you train a model?**
No model was trained. The scores come from hand-written rules plus a *pre-trained* sentence
embedding model (all-MiniLM-L6-v2) used for inference only. Training needs real outcome data
(applications, hires), which a demo doesn't have; training on synthetic data would only learn
my own assumptions back. The feedback feature hides matches, but it deliberately doesn't change
scores.

**How do you know the weights are right?**
They're explicit, documented assumptions per career stage, not fitted values. They are
validated for internal consistency (sum to 1, no unknown components) and tested for behaviour:
juniors aren't penalised for missing job history, shifters get transferable-skill credit, and
results are monotonic in skills. With real outcome data I'd evaluate and tune them; I haven't
claimed accuracy I can't measure.

**What happens when the embedding model isn't available?**
The semantic component becomes "unknown" and its weight is shared out over the rule components.
For career fit, the rule weights are the previous version's weights scaled by 0.9, so
rules-only scores are mathematically identical to the pre-semantic version (tested). Responses
include a `semantic.status` so the UI can say why.

**Why store the token in localStorage instead of an httpOnly cookie?**
It's a trade-off. localStorage is readable by any script on the page, so XSS is the risk.
Mitigations:
- the app renders no untrusted HTML;
- tokens are short-lived and re-checked against the DB on every request;
- the production nginx sets a strict CSP (`script-src 'self'`, `connect-src 'self'`).

Cookies would remove script access but add CSRF protection, SameSite and cookie-path concerns.
For this scope I judged that more moving parts for limited gain, and I documented the choice.

**How do you prevent one user from reading another user's data?**
Three layers:
1. `user_id` only ever comes from the verified token.
2. Repositories require it, and every query filters by it.
3. Tests at two levels: per-resource cross-user tests (404 with the same body as "not found"),
   plus structural tests that scan the OpenAPI schema for any `user_id` parameter and for
   unauthenticated access.

**How would this scale to millions of jobs?**
Today all active jobs (capped at 2,000) are scored in memory, which took about 0.04 s
warm for the 62 sample jobs on my machine (a local measurement, not a benchmark). At scale I'd:
- start using the HNSW index, plus SQL filters, to pre-filter candidates, then run the exact rules
  on the top few hundred;
- move rate limits and caches to Redis;
- precompute job embeddings in a background worker.

**What was the hardest bug or design issue?**
Some good examples from the history:
- **Unknown data scored as zero:** this unfairly punished incomplete profiles. The fix was to
  redistribute the weight of unknown components and report `data_completeness`.
- **Career skills were language-locked:** a Java developer scored poorly for "Backend
  Developer". The fix was skill alternatives, in the data and the engine.
- **Boilerplate skewed similarity:** shared sample-listing text inflated similarity between
  unrelated jobs, so it's stripped before embedding.

**What would you do next?**
CI on pull requests, refresh tokens with revocation, Redis-backed rate limiting, malware scanning
for uploads, an admin UI, and real listings with links to the originals.

## Honest limitations (say these before you're asked)

- **Data:** the job catalogue is synthetic, and the career catalogue (15 roles) is hand-curated.
- **No accuracy figures:** there's no real outcome data, so no precision/recall or hiring
  metrics exist, and none are claimed.
- **Resume extraction:** rule-based and English-only, with no OCR.
- **Single process:** the rate limiter and model cache are in memory. The Docker setup is a
  demo deployment: no TLS, backups or monitoring.
- **Sessions:** no refresh tokens; registered sessions last 60 minutes.

## Demo script (5 minutes)

1. Landing page → **Try the demo** (guest, no sign-up).
2. Profile → **Use example "Fresh graduate → backend"**. Show the skills with levels and the
   completeness checklist.
3. **Job matches:** walk through eligibility vs compatibility vs potential, then open **Full
   breakdown** and show that the points add up and unknown components are labelled.
4. **Career paths** → Machine Learning Engineer: show the learning plan, the stepping stone
   ("Backend Developer first") and the disclaimer.
5. **Resume:** upload `frontend/e2e/fixtures/sample-resume.pdf` (a synthetic person). Show the
   per-field review, "same as now", the contact details that are never applied, and apply.
6. Mark a match **not relevant** (it hides; the score is unchanged), then **Create an account**,
   which keeps all the guest data.
7. **Account → Delete everything:** show that the data and the stored file are removed.
8. Optionally, `/docs` (OpenAPI) and a quick `pytest backend -q` run.
