"""Load the skill vocabulary from backend/data/skills.json (idempotent, never deletes).

Run from the project root:  python -m app.scripts.seed_skills
"""

import app.db.models  # noqa: F401  (register all models)
from app.core.database import SessionLocal
from app.modules.skills.service import SeedResult, load_seed_file, seed_skills


def main() -> SeedResult:
    with SessionLocal() as db:
        result = seed_skills(db, load_seed_file())
    print(
        f"Skills created: {result.skills_created}, updated: {result.skills_updated}; "
        f"aliases created: {result.aliases_created}"
    )
    return result


if __name__ == "__main__":
    main()
