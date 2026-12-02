"""Load the skill vocabulary, then the synthetic sample job dataset (idempotent, never deletes).

Run from the project root:  python -m app.scripts.seed_jobs [--no-embed]

Afterwards it refreshes job embeddings (best effort): if the local model isn't available the
seed still succeeds, and `python -m app.scripts.embed_jobs` can be run later.
"""

import argparse

import app.db.models  # noqa: F401  (register all models)
from app.core.database import SessionLocal
from app.modules.jobs.seed import JobSeedResult, load_sample_jobs, seed_jobs
from app.modules.skills.service import load_seed_file, seed_skills
from app.scripts import embed_jobs


def main(argv: list[str] | None = None) -> JobSeedResult:
    parser = argparse.ArgumentParser(description="Seed skills and sample jobs.")
    parser.add_argument("--no-embed", action="store_true", help="skip embedding refresh")
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        seed_skills(db, load_seed_file())  # jobs reference skills by slug/alias
        result = seed_jobs(db, load_sample_jobs())
    print(
        f"Sample jobs created: {result.created}, updated: {result.updated}, "
        f"unchanged: {result.unchanged}"
    )
    if not args.no_embed and embed_jobs.main([]) != 0:
        print("Seeding done; embeddings skipped (run app.scripts.embed_jobs later).")
    return result


if __name__ == "__main__":
    main()
