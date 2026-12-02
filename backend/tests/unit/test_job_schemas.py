"""Job request/filter validation and sample-labelling rules (no database)."""

import pytest
from pydantic import ValidationError

from app.modules.jobs.schemas import (
    EXTERNAL_NOTICE,
    SAMPLE_NOTICE,
    JobCreate,
    JobFilters,
    JobUpdate,
    listing_notice,
)
from app.shared.enums import JobSource
from tests.conftest import job_payload


def test_valid_payload_defaults_to_sample_source() -> None:
    job = JobCreate(**job_payload())
    assert job.source is JobSource.SAMPLE
    assert job.external_url is None
    assert job.is_active is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "   "},
        {"description": "too short"},
        {"category": "astronomy"},
        {"work_mode": "moon"},
        {"required_skills": []},
        {"required_skills": [{"skill": "python", "min_proficiency": 6}]},
        {"required_skills": [{"skill": "python"}] * 31},
        {"salary_min": 900, "salary_max": 100, "salary_currency": "USD"},
        {"salary_min": 100, "salary_max": 900},  # no currency
        {"salary_currency": "USD"},  # currency without salary
        {"source": "external"},  # external needs a URL
        {"external_url": "https://example.com/job"},  # sample must not have one
        {"source": "external", "external_url": "http://example.com/job"},  # https only
        {"source": "external", "external_url": "not a url"},
        {"source_key": "Has Spaces"},
        {"nice_to_have_skills": [{"skill": " Python "}]},  # same skill in both lists
        {"user_id": "00000000-0000-0000-0000-000000000000"},
    ],
)
def test_job_create_rejects_invalid(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        JobCreate(**job_payload(**overrides))


def test_external_job_with_https_url() -> None:
    job = JobCreate(**job_payload(source="external", external_url="https://example.com/jobs/42"))
    assert job.external_url == "https://example.com/jobs/42"


@pytest.mark.parametrize("field", ["title", "category", "source", "is_active", "required_skills"])
def test_job_update_cannot_null_required_fields(field: str) -> None:
    with pytest.raises(ValidationError, match="cannot be null"):
        JobUpdate(**{field: None})


def test_job_update_scalar_changes_exclude_skill_lists() -> None:
    update = JobUpdate(title="New", location=None, required_skills=[{"skill": "go"}])
    assert update.scalar_changes() == {"title": "New", "location": None}


def test_filters_require_currency_with_min_salary() -> None:
    with pytest.raises(ValidationError, match="currency"):
        JobFilters(min_salary=1000)
    assert JobFilters(min_salary=1000, currency="php").currency == "PHP"


@pytest.mark.parametrize(
    "params", [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"sort": "random"}]
)
def test_filters_bounds(params: dict) -> None:
    with pytest.raises(ValidationError):
        JobFilters(**params)


def test_blank_text_filters_become_none() -> None:
    f = JobFilters(q="   ", location=" ", company="")
    assert (f.q, f.location, f.company) == (None, None, None)


def test_listing_notice_never_presents_samples_as_real() -> None:
    assert listing_notice(JobSource.SAMPLE) == SAMPLE_NOTICE
    assert "not a real job opening" in SAMPLE_NOTICE
    assert listing_notice(JobSource.EXTERNAL) == EXTERNAL_NOTICE
