"""Rule-based extraction from resume text (pure; uses the shipped skill vocabulary file)."""

from datetime import date

import pytest

from app.modules.resumes.parser import (
    VocabularyTerm,
    extract_contacts,
    extract_education,
    extract_job_titles,
    extract_name,
    extract_skills,
    extract_summary,
    extract_years_experience,
    parse_resume,
    split_sections,
)
from app.modules.skills.service import load_seed_file
from tests.resume_files import SAMPLE_RESUME_LINES

VOCAB = [VocabularyTerm(e.slug, e.name, tuple(e.aliases)) for e in load_seed_file()]
TODAY = date(2026, 12, 2)
SAMPLE = "\n".join(SAMPLE_RESUME_LINES)


def slugs(text: str) -> set[str]:
    return {s["skill"] for s in extract_skills(text, VOCAB)}


# --- full parse ------------------------------------------------------------------------------


def test_full_parse_of_sample_resume() -> None:
    r = parse_resume(SAMPLE, VOCAB, TODAY)
    assert r["name"] == {"value": "Juan Dela Cruz", "confidence": "medium"}
    assert r["contact"]["emails"] == ["juan.delacruz@example.com"]
    assert r["contact"]["phones"] == ["+63 917 123 4567"]
    assert r["contact"]["links"] == ["linkedin.com/in/juandc"]
    assert r["job_titles"] == ["Backend Developer", "Junior Developer"]
    assert {"python", "sql", "docker", "react", "git", "fastapi", "postgresql"} <= {
        s["skill"] for s in r["skills"]
    }
    assert r["education"]["level"] == "bachelor"
    assert r["education"]["field_of_study"] == "Computer Science"
    assert r["years_experience"] == {"value": 4.0, "method": "stated", "confidence": "medium"}
    assert r["summary"]["value"].startswith("Backend developer with 4 years")
    assert any("suggestions" in w for w in r["warnings"])


def test_parse_is_deterministic() -> None:
    assert parse_resume(SAMPLE, VOCAB, TODAY) == parse_resume(SAMPLE, VOCAB, TODAY)


def test_draft_payload_never_contains_name_or_contact_details() -> None:
    draft = parse_resume(SAMPLE, VOCAB, TODAY)["draft_apply_payload"]
    assert set(draft) == {"profile", "skills"}
    assert set(draft["profile"]) <= {
        "current_title", "education_level", "field_of_study", "years_experience", "summary",
    }  # fmt: skip
    flat = str(draft)
    assert "Juan" not in flat and "@" not in flat and "917" not in flat
    assert all(set(s) == {"skill"} for s in draft["skills"])  # proficiency is never guessed


def test_low_confidence_values_stay_out_of_the_draft() -> None:
    text = "\n".join(
        [
            "EXPERIENCE",
            "Data Analyst | Kalinaw | Jan 2020 - Dec 2021",
            "EDUCATION",
            "BS in Statistics (Expected 2027)",
        ]
    )
    r = parse_resume(text, VOCAB, TODAY)
    assert r["years_experience"]["confidence"] == "low"
    assert r["education"]["confidence"] == "low"
    draft = r["draft_apply_payload"]["profile"]
    assert "years_experience" not in draft and "education_level" not in draft
    assert draft["current_title"] == "Data Analyst"


def test_empty_text() -> None:
    r = parse_resume("", VOCAB, TODAY)
    assert (r["name"], r["skills"], r["job_titles"]) == (None, [], [])
    assert r["draft_apply_payload"] == {"profile": {}, "skills": []}


# --- pieces ----------------------------------------------------------------------------------


def test_sections_are_detected_case_insensitively() -> None:
    sections = split_sections(["Top line", "Work Experience:", "a", "EDUCATION", "b"])
    assert sections == {"header": ["Top line"], "experience": ["a"], "education": ["b"]}


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (["MARIA SANTOS", "maria@example.com"], "MARIA SANTOS"),
        (["Curriculum Vitae", "Ana Reyes"], "Ana Reyes"),
        (["Senior Software Engineer", "Ben Cruz"], "Ben Cruz"),  # titles aren't names
        (["call me at 0917 123 4567"], None),
    ],
)
def test_name(header, expected) -> None:
    result = extract_name(header)
    assert (result["value"] if result else None) == expected


def test_contacts_ignore_year_ranges() -> None:
    contacts = extract_contacts("Phone: (02) 8123-4567 ext\n2019 - 2021\nmobile 09171234567")
    assert contacts["phones"] == ["(02) 8123-4567", "09171234567"]


@pytest.mark.parametrize(
    ("text", "present", "absent"),
    [
        ("Skilled in postgres and k8s", {"postgresql", "kubernetes"}, set()),
        ("I excel at teamwork", {"teamwork"}, {"excel"}),  # lowercase verb ≠ Microsoft Excel
        ("Advanced Excel and Power BI", {"excel", "power-bi"}, set()),
        ("Let's go to the next rest stop", set(), {"go", "rest-api", "nextjs"}),
        ("C++ and C# developer", {"cpp", "csharp"}, {"c"}),
        ("golang microservices", {"go", "microservices"}, set()),
        ("Built REST APIs", {"rest-api"}, set()),
    ],
)
def test_skill_matching_avoids_common_word_false_positives(text, present, absent) -> None:
    found = slugs(text)
    assert present <= found
    assert not (absent & found)


def test_job_titles_from_experience_lines_not_sentences() -> None:
    sections = {
        "experience": [
            "IT Support Specialist - Kalinaw Systems - 2018 to 2020",
            "Worked with the senior engineer to resolve many tickets every single day for users.",
            "Help Desk Technician, Pacific Ledger",
        ]
    }
    assert extract_job_titles(sections) == ["IT Support Specialist", "Help Desk Technician"]


@pytest.mark.parametrize(
    ("line", "level", "field"),
    [
        ("Bachelor of Science in Computer Science", "bachelor", "Computer Science"),
        ("BSIT - Polytechnic University", "bachelor", "Information Technology"),
        ("Master of Business Administration", "master", "Business Administration"),
        ("Doctor of Philosophy in Physics", "doctorate", "Physics"),
        ("Senior High School - STEM strand", "high_school", None),
        ("TESDA NC II Computer Systems Servicing", "vocational", None),
    ],
)
def test_education(line, level, field) -> None:
    result = extract_education({"education": [line]})
    assert (result["level"], result["field_of_study"]) == (level, field)


def test_highest_degree_wins() -> None:
    lines = ["Bachelor of Arts in History", "Master of Science in Data Science"]
    assert extract_education({"education": lines})["level"] == "master"


def test_short_degree_ignored_outside_education_section() -> None:
    assert extract_education({"header": ["BS detector expert"]}) is None


def test_years_from_merged_date_ranges_excluding_education() -> None:
    sections = {
        "experience": [
            "Developer | A | Jan 2020 - Dec 2021",  # 24 months
            "Freelance | B | Jun 2021 - Jun 2022",  # overlaps: +6 months
            "Consultant 2023 - Present",  # Jan 2023 – Dec 2026 = 48 months
        ],
        "education": ["University 2010 - 2014"],  # never counted
    }
    result = extract_years_experience("", sections, TODAY)
    assert result == {"value": 6.5, "method": "date_ranges", "confidence": "low"}


def test_stated_years_win_over_ranges() -> None:
    text = "Over 7+ years of professional experience in support."
    assert extract_years_experience(text, {}, TODAY)["value"] == 7.0


def test_future_or_inverted_ranges_are_ignored() -> None:
    sections = {"experience": ["Role 2030 - 2031", "Role 2022 - 2020"]}
    assert extract_years_experience("", sections, TODAY) is None


def test_summary_from_summary_section_only() -> None:
    assert extract_summary({"summary": ["Curious analyst.", "Loves SQL."]})["value"] == (
        "Curious analyst. Loves SQL."
    )
    assert extract_summary({"header": ["no heading"]}) is None
