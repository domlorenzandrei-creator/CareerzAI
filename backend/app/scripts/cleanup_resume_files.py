"""Delete stored resume files that no database row references (safe to re-run).

Covers files left behind by crashes or by rows deleted with raw SQL. Files younger than one
hour are skipped (they may belong to an upload still in progress).

Run from the project root:  python -m app.scripts.cleanup_resume_files [--dry-run]
"""

import argparse

import app.db.models  # noqa: F401  (register all models)
from app.core.database import SessionLocal
from app.modules.resumes.service import sweep_orphan_files


def main(argv: list[str] | None = None) -> list[str]:
    parser = argparse.ArgumentParser(description="Remove unreferenced resume files.")
    parser.add_argument("--dry-run", action="store_true", help="only report, delete nothing")
    args = parser.parse_args(argv)
    with SessionLocal() as db:
        orphans = sweep_orphan_files(db, dry_run=args.dry_run)
    verb = "Would delete" if args.dry_run else "Deleted"
    print(f"{verb} {len(orphans)} orphaned resume file(s).")
    return orphans


if __name__ == "__main__":
    main()
