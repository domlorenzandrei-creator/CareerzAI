# CareerMatch API reference

The live, always-current reference is the OpenAPI documentation the API serves itself:
<http://localhost:8000/docs> (Swagger UI) and <http://localhost:8000/redoc>. This page is a
compact overview with examples.

- **Base path:** `/api/v1`. All bodies are JSON unless noted.
- **Errors:** `{"detail": "...", "code": "machine_readable_code"}`. Validation errors (422) list
  fields without echoing submitted values.
- **Auth:** 🔒 = `Authorization: Bearer <token>` (from login, guest or guest conversion).
  🛡️ = admin only (granted with `python -m app.scripts.make_admin EMAIL`; there is no API for it).
- **Identity comes only from the token.** No endpoint accepts a user id. Another user's resources
  answer 404, exactly like ones that don't exist.

## Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health`, `GET /health/db` | Liveness; readiness with database + pgvector check (503 if the DB is down) |
| `POST /auth/register` | Create an account (`email`, `password` 8–128 chars) → 201. 409 `email_taken` |
| `POST /auth/login` | Email + password → access token (60 min). 401 `invalid_credentials` |
| `POST /auth/guest` | Temporary guest account + token (24 h) → 201 |
| `POST /auth/guest/convert` | 🔒 guests only: add email + password to the *same* account, keeping all data → new token |
| `GET /me` · `DELETE /me` | 🔒 Current user · delete the account and **all** its data (incl. resume file) |
| `GET /skills?q=&category=&limit=` | Search the skill vocabulary (names, slugs, aliases) |
| `POST · GET · PATCH /me/profile` | 🔒 Create (`career_stage` required), read, partially update the profile |
| `GET · POST /me/profile/skills` | 🔒 List / add a skill: `{"skill": "postgres", "proficiency": 4}` |
| `PATCH · DELETE /me/profile/skills/{id}` | 🔒 Change level or years / remove |
| `GET /jobs` · `GET /jobs/{id}` | Public catalogue (active listings), filters below |
| `GET · POST /admin/jobs`, `GET · PATCH /admin/jobs/{id}` | 🛡️ Manage listings; `{"is_active": false}` unpublishes |
| `GET /me/recommendations` | 🔒 Ranked matches: `limit`, `offset`, `include_ineligible`, `include_dismissed`, `min_score`, `category`, `work_mode` |
| `GET /me/recommendations/{job_id}` | 🔒 Full breakdown: components, eligibility reasons, gaps, suggestions |
| `PUT · DELETE /me/recommendations/{job_id}/feedback` | 🔒 `{"verdict": "relevant" \| "not_relevant", "reason"?}`; not_relevant hides the job. Never changes scores |
| `GET /me/saved-jobs` · `PUT · DELETE /me/saved-jobs/{job_id}` | 🔒 Bookmarks (PUT is idempotent: 201 new, 200 existing) |
| `GET /career-roles` · `GET /career-roles/{slug}` | Public career catalogue (`q`, `category`, `limit`, `offset`) |
| `GET /me/career-recommendations` | 🔒 Careers ranked by fit (`category`, `limit`, `offset`) |
| `GET /me/career-recommendations/{slug}` | 🔒 Fit breakdown, gaps, learning plan, next steps, stepping stone |
| `PUT /me/resume` | 🔒 Upload/replace (multipart `file`, PDF/DOCX ≤ 5 MB) → metadata + suggestions |
| `GET /me/resume` · `GET /me/resume/extraction` · `GET /me/resume/file` | 🔒 Metadata · suggestions · download (`resume.pdf`/`.docx`) |
| `POST /me/resume/apply` | 🔒 Apply the values the user approved: `{career_stage?, profile?, skills?}` |
| `DELETE /me/resume` | 🔒 Delete the file and extracted data |

Rate limits (per client address, in-memory): login 10/min, registration and guest conversion
20/hour, guest sessions 30/hour → 429 `rate_limited` with `Retry-After`.

## Job catalogue filters (`GET /jobs`)

| Param | Example | Notes |
|---|---|---|
| `q` | `q=python api -senior` | Full-text: stemming, `"phrases"`, `-exclusions`; sorts by relevance |
| `category` | `category=data&category=ai_ml` | backend, frontend, fullstack, data, ai_ml, cybersecurity, cloud_devops, it_support |
| `work_mode`, `employment_type`, `seniority` | `work_mode=remote` | Repeatable |
| `skills` | `skills=python&skills=postgres` | Job must list **all**; aliases accepted |
| `location`, `company` | `location=manila` | Case-insensitive contains |
| `source` | `source=external` | `sample` or `external` |
| `max_years_experience` | `max_years_experience=2` | Jobs requiring at most N years |
| `min_salary` + `currency` | `min_salary=50000&currency=PHP` | Monthly amounts, same currency only |
| `sort` | `sort=salary_high` | relevance, newest, oldest, salary_high, salary_low, title |
| `limit`, `offset` | `limit=20&offset=40` | Response: `{items, total, limit, offset, notice}` |

Every listing carries `source`, `is_sample` and `listing_notice`; the seeded catalogue is synthetic.

## Profile fields

`career_stage` (`student`, `fresh_graduate`, `career_shifter`, `experienced`), `headline`,
`summary`, `current_title`, `target_roles` (≤ 10), `years_experience` (0–60), `education_level`,
`field_of_study`, `location`, `preferred_work_mode` (`onsite`, `hybrid`, `remote`, or null),
`desired_salary_min` + `salary_currency` (set together). Skill proficiency: 1 beginner ·
2 elementary · 3 intermediate · 4 advanced · 5 expert.

## Resume upload errors

| Status / code | Meaning |
|---|---|
| 413 | File over 5 MB (request over 6 MB is refused before parsing) |
| 415 `unsupported_file_type` / `mime_type_mismatch` | Not .pdf/.docx, or declared type doesn't match |
| 422 `empty_file`, `invalid_file_content`, `malformed_file` | Empty, not really a PDF/DOCX, or broken |
| 422 `encrypted_pdf`, `too_many_pages`, `macro_enabled_document` | Password-protected, over 30 pages, macros |

Scanned/image-only PDFs are accepted with `extraction.status = "no_text"` (there's no OCR).

## Examples (PowerShell)

```powershell
$body = @{ email = "ada@example.com"; password = "correct-horse-battery" } | ConvertTo-Json
Invoke-RestMethod -Method Post http://localhost:8000/api/v1/auth/register -ContentType application/json -Body $body
$token = (Invoke-RestMethod -Method Post http://localhost:8000/api/v1/auth/login -ContentType application/json -Body $body).access_token
$h = @{ Authorization = "Bearer $token" }

Invoke-RestMethod -Method Post http://localhost:8000/api/v1/me/profile -Headers $h -ContentType application/json `
  -Body (@{ career_stage = "fresh_graduate"; target_roles = @("Backend Developer") } | ConvertTo-Json)
Invoke-RestMethod -Method Post http://localhost:8000/api/v1/me/profile/skills -Headers $h -ContentType application/json `
  -Body (@{ skill = "python"; proficiency = 3 } | ConvertTo-Json)
Invoke-RestMethod "http://localhost:8000/api/v1/me/recommendations?limit=5" -Headers $h
Invoke-RestMethod "http://localhost:8000/api/v1/me/career-recommendations?limit=3" -Headers $h

# Resume upload (curl.exe ships with Windows; the type must be exact)
curl.exe -X PUT http://localhost:8000/api/v1/me/resume -H "Authorization: Bearer $token" `
  -F "file=@C:\path\to\cv.pdf;type=application/pdf"
```
