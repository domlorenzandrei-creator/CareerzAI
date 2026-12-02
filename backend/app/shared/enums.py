"""Domain vocabularies shared by several modules (profiles, jobs, recommendations).

Changing or adding a value requires an Alembic migration (the DB enforces them via CHECK).
"""

from enum import IntEnum, StrEnum


class ProficiencyLevel(IntEnum):
    """Self-rated skill level stored as 1–5 (DB CHECK) and compared numerically in scoring."""

    BEGINNER = 1
    ELEMENTARY = 2
    INTERMEDIATE = 3
    ADVANCED = 4
    EXPERT = 5


class CareerStage(StrEnum):
    STUDENT = "student"
    FRESH_GRADUATE = "fresh_graduate"
    CAREER_SHIFTER = "career_shifter"
    EXPERIENCED = "experienced"


class WorkMode(StrEnum):
    ONSITE = "onsite"
    HYBRID = "hybrid"
    REMOTE = "remote"


class EmploymentType(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"


class SeniorityLevel(StrEnum):
    INTERN = "intern"
    ENTRY = "entry"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"


class JobSource(StrEnum):
    """Where a listing comes from. SAMPLE = synthetic demo data, never a real opening."""

    SAMPLE = "sample"
    EXTERNAL = "external"  # a real posting added by an admin, with a link to the original


class JobCategory(StrEnum):
    BACKEND = "backend"
    FRONTEND = "frontend"
    FULLSTACK = "fullstack"
    DATA = "data"
    AI_ML = "ai_ml"
    CYBERSECURITY = "cybersecurity"
    CLOUD_DEVOPS = "cloud_devops"
    IT_SUPPORT = "it_support"
    OTHER = "other"


class EducationLevel(StrEnum):
    """Ordered from lowest to highest; use `.rank` for comparisons."""

    HIGH_SCHOOL = "high_school"
    VOCATIONAL = "vocational"
    ASSOCIATE = "associate"
    BACHELOR = "bachelor"
    MASTER = "master"
    DOCTORATE = "doctorate"

    @property
    def rank(self) -> int:
        return list(EducationLevel).index(self)
