"""Grant or revoke catalogue-admin rights for a registered user.

Run from the project root:
    python -m app.scripts.make_admin someone@example.com
    python -m app.scripts.make_admin someone@example.com --revoke

There is intentionally no API for this: becoming an admin requires shell + database access.
"""

import argparse
import sys

import app.db.models  # noqa: F401  (register all models)
from app.core.database import SessionLocal
from app.core.exceptions import NotFoundError
from app.modules.users.service import set_admin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("email")
    parser.add_argument("--revoke", action="store_true", help="remove admin rights instead")
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        try:
            user = set_admin(db, args.email, not args.revoke)
        except NotFoundError as exc:
            print(exc.detail, file=sys.stderr)
            return 1
    print(f"User {user.id}: is_admin={user.is_admin}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
