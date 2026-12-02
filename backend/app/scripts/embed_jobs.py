"""Generate or refresh semantic embeddings for all jobs (safe to re-run).

Run from the project root:
    python -m app.scripts.embed_jobs            # only jobs whose text changed or never embedded
    python -m app.scripts.embed_jobs --force    # recompute every job

Uses the locally cached model (offline). Exit code 1 if the model can't be loaded.
"""

import argparse
import sys
import time

import app.db.models  # noqa: F401  (register all models)
from app.core.database import SessionLocal
from app.modules.jobs.service import list_all_jobs, refresh_job_embeddings
from app.shared.embeddings import get_embedder

LOAD_TIMEOUT_SECONDS = 600  # a cold first import of torch can be slow on some disks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Embed job listings for semantic matching.")
    parser.add_argument("--force", action="store_true", help="re-embed every job")
    args = parser.parse_args(argv)

    embedder = get_embedder()
    if embedder is None:
        print("Semantic matching is disabled (SEMANTIC_MATCHING_ENABLED=false).", file=sys.stderr)
        return 1
    started = time.perf_counter()
    if not embedder.wait_until_ready(LOAD_TIMEOUT_SECONDS):
        print(
            f"Embedding model '{embedder.model_name}' is unavailable. Is it cached locally? "
            "Set EMBEDDING_ALLOW_DOWNLOAD=true once to download it.",
            file=sys.stderr,
        )
        return 1
    loaded = time.perf_counter()

    with SessionLocal() as db:
        jobs = list_all_jobs(db)
        count = refresh_job_embeddings(db, jobs, embedder, force=args.force)
    done = time.perf_counter()
    print(
        f"Model {embedder.model_name} ready in {loaded - started:.1f}s. "
        f"Embedded {count} of {len(jobs)} job(s) in {done - loaded:.2f}s "
        f"({len(jobs) - count} unchanged, reused)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
