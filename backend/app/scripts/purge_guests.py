"""Delete expired guest accounts (and, via ON DELETE CASCADE, all their data).

Run from the project root:  python -m app.scripts.purge_guests
(Schedule it, e.g. Windows Task Scheduler or cron, once real users exist.)
"""

import app.db.models  # noqa: F401  (register all models)
from app.core.database import SessionLocal
from app.modules.users.service import purge_expired_guests


def main() -> int:
    with SessionLocal() as db:
        deleted = purge_expired_guests(db)
    print(f"Deleted {deleted} expired guest account(s).")
    return deleted


if __name__ == "__main__":
    main()
