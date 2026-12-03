"""Import every ORM model module here.

Alembic (and the test suite) import this file so that `Base.metadata` knows about all tables
and string-based relationships (e.g. `relationship("Skill")`) can be resolved.
"""

from app.db.base import Base
from app.modules.jobs.models import Job, JobEmbedding, JobSkill
from app.modules.profiles.models import CandidateProfile, ProfileEmbedding, ProfileSkill
from app.modules.recommendations.models import RecommendationFeedback
from app.modules.resumes.models import Resume
from app.modules.saved_jobs.models import SavedJob
from app.modules.skills.models import Skill, SkillAlias
from app.modules.users.models import User

__all__ = [
    "Base",
    "CandidateProfile",
    "Job",
    "JobEmbedding",
    "JobSkill",
    "ProfileEmbedding",
    "ProfileSkill",
    "RecommendationFeedback",
    "Resume",
    "SavedJob",
    "Skill",
    "SkillAlias",
    "User",
]
