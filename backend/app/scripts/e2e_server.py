"""Run the API against a dedicated end-to-end test database (used by the Playwright suite).

    python -m app.scripts.e2e_server [--port 8100]

- Database: `<DATABASE_URL database>_e2e` on the same server (e.g. `careermatch_e2e`). It is
  created if missing, migrated to head and seeded with the skill vocabulary and sample jobs.
  Users (and everything they own) from earlier runs are deleted first, so every run starts
  clean. The script refuses to touch any database whose name doesn't end in `_e2e`.
- Resume files go to `var/e2e-resumes` (cleared at start), never to the normal storage.
- Rate limiting is off: the suite signs up many accounts from one address.

The real development database is never used; credentials stay inside this process.
"""

import argparse
import os
import shutil

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import PROJECT_ROOT, get_settings

E2E_RESUME_DIR = PROJECT_ROOT / "var" / "e2e-resumes"


def e2e_database_url(base_url: str) -> str:
    url = make_url(base_url)
    return url.set(database=f"{url.database}_e2e").render_as_string(hide_password=False)


def _ensure_database(url: str) -> None:
    parsed = make_url(url)
    if not (parsed.database or "").endswith("_e2e"):
        raise SystemExit(f"Refusing to prepare non-e2e database {parsed.database!r}")
    admin = create_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": parsed.database}
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{parsed.database}"'))
    finally:
        admin.dispose()


def prepare(url: str) -> None:
    from alembic import command
    from alembic.config import Config

    _ensure_database(url)
    cfg = Config(str(PROJECT_ROOT / "backend" / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "head")

    import app.db.models  # noqa: F401  (register all models)
    from app.core.database import SessionLocal
    from app.modules.jobs.seed import load_sample_jobs, seed_jobs
    from app.modules.skills.service import load_seed_file, seed_skills

    with SessionLocal() as db:
        db.execute(text("DELETE FROM users"))  # CASCADE: profiles, resumes, saved jobs, ...
        db.commit()
        seed_skills(db, load_seed_file())
        seed_jobs(db, load_sample_jobs())
    shutil.rmtree(E2E_RESUME_DIR, ignore_errors=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the API on the e2e test database.")
    parser.add_argument("--port", type=int, default=8100)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args(argv)

    url = e2e_database_url(get_settings().database_url)
    # Settings read the environment first; set the overrides before the app is imported.
    os.environ["DATABASE_URL"] = url
    os.environ["RESUME_STORAGE_DIR"] = str(E2E_RESUME_DIR)
    os.environ["RATE_LIMIT_ENABLED"] = "false"
    get_settings.cache_clear()

    prepare(url)
    print(f"E2E database ready: {make_url(url).database}", flush=True)

    import uvicorn

    uvicorn.run("app.main:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
