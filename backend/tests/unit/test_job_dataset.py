"""The shipped sample job dataset must be valid, diverse, and clearly synthetic (no database)."""

from collections import Counter

from app.modules.jobs.seed import SAMPLE_FOOTER, load_sample_jobs, load_templates
from app.modules.skills.service import load_seed_file, normalize_skill_text
from app.shared.enums import EmploymentType, JobCategory, JobSource, SeniorityLevel

JOBS = load_sample_jobs()
REQUIRED_CATEGORIES = {
    JobCategory.BACKEND,
    JobCategory.FRONTEND,
    JobCategory.FULLSTACK,
    JobCategory.DATA,
    JobCategory.AI_ML,
    JobCategory.CYBERSECURITY,
    JobCategory.CLOUD_DEVOPS,
    JobCategory.IT_SUPPORT,
}


def test_dataset_size_and_category_coverage() -> None:
    assert len(JOBS) >= 50
    counts = Counter(j.category for j in JOBS)
    assert set(counts) >= REQUIRED_CATEGORIES
    assert min(counts[c] for c in REQUIRED_CATEGORIES) >= 5


def test_dataset_covers_every_career_level_and_mode() -> None:
    assert {j.seniority for j in JOBS} == set(SeniorityLevel)
    assert {j.work_mode for j in JOBS} == {"onsite", "hybrid", "remote"}
    assert EmploymentType.INTERNSHIP in {j.employment_type for j in JOBS}
    assert len({j.company_name for j in JOBS}) >= 10


def test_every_job_is_clearly_synthetic() -> None:
    for job in JOBS:
        assert job.source is JobSource.SAMPLE
        assert job.external_url is None
        assert job.source_key and job.source_key.startswith("sample:")
        assert SAMPLE_FOOTER in job.description


def test_source_keys_are_unique() -> None:
    keys = [j.source_key for j in JOBS]
    assert len(keys) == len(set(keys))


def test_internships_are_intern_level() -> None:
    for job in JOBS:
        if job.employment_type is EmploymentType.INTERNSHIP:
            assert job.seniority is SeniorityLevel.INTERN


def test_salaries_are_consistent() -> None:
    for job in JOBS:
        if job.salary_min is not None:
            assert 0 < job.salary_min <= job.salary_max
            assert job.salary_currency in {"PHP", "USD", "SGD"}


def test_every_referenced_skill_exists_in_the_vocabulary() -> None:
    known = set()
    for entry in load_seed_file():
        known |= {entry.slug, normalize_skill_text(entry.name)}
        known |= {normalize_skill_text(a) for a in entry.aliases}
    for template in load_templates():
        for skill in template.required_skills + template.nice_to_have_skills:
            assert normalize_skill_text(skill) in known, f"{template.key}: unknown skill {skill}"
