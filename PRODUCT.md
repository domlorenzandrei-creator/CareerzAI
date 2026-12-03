# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Two audiences, weighted equally:

- **Job seekers** at four career stages: students, fresh graduates, career shifters, and experienced professionals. They want to know which jobs and career paths fit them, and why. Guests can try it without signing up; registered users keep their data.
- **Portfolio reviewers** (recruiters, hiring managers, engineers) judging the project as the work of a future backend engineer. They need to see the backend's capabilities clearly and trust what the UI shows.

## Product Purpose

CareerzAI is an explainable job and career recommendation engine. It combines hand-written rules with a pre-trained local text-embedding model; no model was trained for it. It ranks jobs for a candidate, recommends next career roles with skill gaps, and extracts profile information from an uploaded PDF/DOCX resume. It is a backend-first, resume-worthy portfolio project; the React frontend demonstrates the FastAPI backend. Success means the scores are understandable and the product is credible both as a tool and as a demo.

## Positioning

Explainable, honest scoring. Every score has a per-component breakdown and plain-English reasons. Unknown data is shown as unknown, never as zero. Scores are never presented as a hiring probability. Everything runs offline with no paid API or external LLM. Matching is also stage-aware, with different rules and weights per career stage.

## Operating Context

- Frontend in `frontend/`: React 19, TypeScript (strict), Vite, Tailwind CSS 4, React Router. Screens: landing, auth, dashboard, profile, job matches and detail, career paths and detail, browse jobs and detail, saved jobs, resume upload and review, account.
- Talks to a FastAPI backend at `/api/v1` (Vite dev proxy; nginx in the production-style Docker stack).
- Developed on Windows; the Playwright e2e suite and Vitest cover the UI.

## Capabilities and Constraints

- Hybrid recommendations: eligibility, weighted compatibility, potential, and local semantic similarity. Every active listing is scored; there is no vector-index retrieval step.
- Career paths: 15 curated roles ranked by fit, with skill gaps, a learning plan and stepping stones.
- Saved jobs, plus relevance feedback that can hide a match but never changes a score.
- Guest sessions last 24 hours and can be converted into an account without losing data.
- Semantic status can be `available`, `warming_up`, `unavailable`, `disabled`, or `no_profile_text`; the UI must handle all of them.
- Hard constraint: no paid APIs or services; core features work offline.
- All job listings are **synthetic sample data** with fictional companies. They must always be labelled as samples (badge plus `listing_notice` / page `notice`) and never presented as live openings.
- Score disclaimers appear on match and career pages. Unknown components are labelled "unknown"; an unrated career shows "–", not 0.
- Resume review: extracted values are shown for review and applied only when the user ticks them. Contact details are "for review only".
- Auth tokens live in localStorage; the session signs out at expiry and on any 401.

## Brand Commitments

- Name: CareerzAI (formerly CareerMatch; some internal names still use `careermatch`).
- Look: neutral zinc, dark-only, with no brand hue. The design system is documented in `DESIGN.md`.
- Voice follows the existing honesty rules: plain English, no hiring-probability words ("probability", "chance", "likely", "odds", "guarantee").

## Evidence on Hand

- Screenshots in `docs/screenshots/`; `README.md`, `docs/API.md`, `docs/PORTFOLIO.md`.
- Real demonstration data is the 62 synthetic sample jobs and 15 curated career roles.
- No real testimonials, users, customers, or employer partnerships exist; do not fabricate any.

## Product Principles

1. **Explain every score.** Show the breakdown and the reasons, not just a number.
2. **Honest about uncertainty.** Unknown is not zero, and a score is not a prediction of being hired.
3. **Never pass off sample data as real.** Labelling is non-negotiable.
4. **User control over their data.** Nothing from a resume changes the profile without explicit approval; users can delete their data.
5. **Works for every stage.** Students through experienced professionals each get fair, context-aware results.

## Accessibility & Inclusion

No formal standard was declared. Existing commitments to preserve: skip link, focus moved to `<main>` on navigation, Escape closes the mobile menu, descriptive `aria-label`s on actions, per-page document titles, and role/label-based selectors in tests.
