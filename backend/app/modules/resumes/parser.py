"""Rule-based resume information extraction (pure functions; no DB, no network, no LLM).

Everything returned is a *suggestion* with a confidence label ("high" | "medium" | "low").
Nothing here is ever written to a profile automatically. `draft_apply_payload` only includes
medium/high-confidence values that map to real profile fields; name and contact details never
do (the profile has no such fields, and they are personal data).
"""

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

PARSER_VERSION = "resume-rules-v1"

_HEADINGS = {
    "summary": {"summary", "professional summary", "profile", "about me", "about",
                "objective", "career objective", "career summary"},
    "experience": {"experience", "work experience", "professional experience", "employment",
                   "employment history", "work history", "relevant experience"},
    "education": {"education", "academic background", "education and training",
                  "educational background"},
    "skills": {"skills", "technical skills", "core competencies", "key skills", "tools"},
    "projects": {"projects", "personal projects"},
    "certifications": {"certifications", "certificates", "licenses", "training"},
}  # fmt: skip
_HEADING_LOOKUP = {h: section for section, names in _HEADINGS.items() for h in names}

_TITLE_WORDS = {
    "engineer", "developer", "analyst", "manager", "specialist", "technician", "administrator",
    "designer", "consultant", "intern", "teacher", "scientist", "architect", "officer",
    "coordinator", "assistant", "agent", "representative", "programmer", "instructor",
    "accountant", "tester", "director", "lead", "supervisor", "nurse", "writer", "researcher",
}  # fmt: skip

# Vocabulary terms that are also everyday words: only matched with their proper capitalisation
# ("Excel", not "excel at"); some are too ambiguous to match on their own at all.
_CASE_SENSITIVE = {"excel", "swift", "rust", "express", "flask", "node", "angular", "django"}
_NEVER_ALONE = {"go", "rest", "next", "spring", "shell", "sales", "r", "c", "pm", "py", "ml"}

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_CANDIDATE = re.compile(r"\+?\(?\d[\d\s().-]{7,}\d")
_LINK = re.compile(
    r"(?:https?://)?(?:www\.)?(?:linkedin\.com/in/|github\.com/)[A-Za-z0-9_\-./]+", re.I
)
_MONTH_NAMES = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_MONTHS = {m: i for i, m in enumerate(_MONTH_NAMES, 1)}
_NOW = r"(?P<now>present|current|now|to date|date)"
_SEP = r"\s*(?:-|–|—|to|until)\s*"
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_RANGE_PATTERNS = [
    re.compile(
        rf"(?P<m1>{_MONTH})\s+(?P<y1>(?:19|20)\d{{2}}){_SEP}"
        rf"(?:(?P<m2>{_MONTH})\s+(?P<y2>(?:19|20)\d{{2}})|{_NOW})",
        re.I,
    ),
    re.compile(
        rf"(?P<n1>\d{{1,2}})/(?P<y1>(?:19|20)\d{{2}}){_SEP}"
        rf"(?:(?P<n2>\d{{1,2}})/(?P<y2>(?:19|20)\d{{2}})|{_NOW})",
        re.I,
    ),
    re.compile(rf"\b(?P<y1>(?:19|20)\d{{2}}){_SEP}(?:(?P<y2>(?:19|20)\d{{2}})\b|{_NOW})", re.I),
]
_STATED_YEARS = re.compile(
    r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b(?:\s+of)?(?:\s+[A-Za-z-]+){0,3}?\s+experience",
    re.I,
)

_DEGREES = [  # highest first
    ("doctorate", re.compile(r"\b(ph\.?\s?d\.?|doctor of|doctorate)\b", re.I)),
    ("master", re.compile(r"\b(master'?s?|m\.?sc\.?|mba|m\.s\.|m\.a\.)\b", re.I)),
    ("bachelor", re.compile(
        r"\b(bachelor'?s?|b\.?sc\.?|b\.s\.|b\.a\.|bs(?:it|cs|ba|ce|ece|ee|ie|ed|n|a|e)?|ab)\b",
        re.I)),
    ("associate", re.compile(r"\bassociate(?:'s)?\s+(?:degree|of|in)\b", re.I)),
    ("vocational", re.compile(
        r"\b(vocational|tesda|tech-voc|national certificate|nc\s?ii)\b", re.I)),
    ("high_school", re.compile(r"\b(high school|senior high|secondary school)\b", re.I)),
]  # fmt: skip
_SHORT_DEGREE_FIELDS = {
    "bsit": "Information Technology", "bscs": "Computer Science",
    "bsba": "Business Administration", "bsece": "Electronics and Communications Engineering",
    "bsee": "Electrical Engineering", "bsce": "Civil Engineering", "bsed": "Secondary Education",
    "bsn": "Nursing", "bsa": "Accountancy",
}  # fmt: skip
_IN_PROGRESS = re.compile(r"\b(expected|ongoing|present|current|candidate|in progress)\b", re.I)


@dataclass(frozen=True)
class VocabularyTerm:
    slug: str
    name: str
    aliases: tuple[str, ...] = ()


# --- sections --------------------------------------------------------------------------------


def split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in lines:
        key = line.strip().rstrip(":").lower()
        if len(key.split()) <= 4 and key in _HEADING_LOOKUP:
            current = _HEADING_LOOKUP[key]
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


# --- individual extractors -------------------------------------------------------------------


def extract_name(header: list[str]) -> dict[str, str] | None:
    for line in header[:5]:
        words = line.split()
        if not 2 <= len(words) <= 4 or len(line) > 50:
            continue
        if any(ch.isdigit() or ch == "@" for ch in line):
            continue
        if any(w.lower().strip(",.") in _TITLE_WORDS for w in words):
            continue
        if line.strip().lower() in _HEADING_LOOKUP or line.strip().lower() in {
            "resume",
            "curriculum vitae",
        }:
            continue
        if all(re.fullmatch(r"[A-Z][A-Za-z'.\-]*|[A-Z][A-Z'.\-]+", w) for w in words):
            return {"value": line.strip(), "confidence": "medium"}
    return None


def extract_contacts(text: str) -> dict[str, list[str]]:
    emails = sorted(set(_EMAIL.findall(text)))
    phones = []
    for candidate in _PHONE_CANDIDATE.findall(text):
        digits = re.sub(r"\D", "", candidate)
        if 10 <= len(digits) <= 15 and candidate.strip() not in phones:
            phones.append(candidate.strip())
    links = sorted(set(_LINK.findall(text)))
    return {"emails": emails, "phones": phones, "links": links}


def _term_pattern(term: str, case_sensitive: bool) -> re.Pattern[str]:
    flags = 0 if case_sensitive else re.I
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9+#])", flags)


def extract_skills(text: str, vocabulary: list[VocabularyTerm]) -> list[dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    for entry in vocabulary:
        for term in (entry.name, *entry.aliases):
            lowered = term.lower()
            if lowered in _NEVER_ALONE:
                continue
            if len(lowered) <= 2 and not re.search(r"[+#.]", lowered):
                continue  # too short to match safely ("js", "ts", "ai")
            case_sensitive = lowered in _CASE_SENSITIVE
            pattern = _term_pattern(entry.name if case_sensitive else term, case_sensitive)
            match = pattern.search(text)
            if match:
                found.setdefault(
                    entry.slug,
                    {
                        "skill": entry.slug,
                        "name": entry.name,
                        "matched": match.group(0),
                        "confidence": "medium" if case_sensitive else "high",
                    },
                )
                break
    return sorted(found.values(), key=lambda s: s["name"].lower())


def _title_segment(line: str) -> str | None:
    for segment in re.split(r"\s[|•·–—]\s|\s-\s|,\s|\sat\s|\t", line):
        segment = segment.strip(" -–—|•")
        words = segment.split()
        if not 1 <= len(words) <= 6 or len(segment) > 70:
            continue
        if any(ch.isdigit() for ch in segment) or "@" in segment or segment.endswith("."):
            continue
        if any(w.lower().strip(",.()") in _TITLE_WORDS for w in words):
            return segment
    return None


def extract_job_titles(sections: dict[str, list[str]]) -> list[str]:
    source = sections.get("experience") or [
        line
        for name, lines in sections.items()
        if name not in ("education", "skills", "summary")
        for line in lines
    ]
    titles: list[str] = []
    for line in source:
        if len(line.split()) > 12:
            continue  # sentences describe duties, they aren't titles
        title = _title_segment(line)
        if title and title.lower() not in {t.lower() for t in titles}:
            titles.append(title)
        if len(titles) == 5:
            break
    return titles


def extract_education(sections: dict[str, list[str]]) -> dict[str, Any] | None:
    lines = sections.get("education") or [line for ls in sections.values() for line in ls]
    in_section = bool(sections.get("education"))
    for level, pattern in _DEGREES:
        for line in lines:
            match = pattern.search(line)
            if not match:
                continue
            short = match.group(0).lower().replace(".", "")
            if level == "bachelor" and not in_section and not short.startswith("bachelor"):
                continue  # "BS"/"AB" alone is too ambiguous outside an Education section
            field = (
                _field_of_study(line[match.end() :], short)
                if level not in ("high_school", "vocational")  # no "field of study" there
                else None
            )
            in_progress = bool(_IN_PROGRESS.search(line))
            return {
                "level": level,
                "field_of_study": field,
                "evidence": line[:120],
                "in_progress": in_progress,
                "confidence": "low" if in_progress else "medium",
            }
    return None


def _field_of_study(after_degree: str, degree_token: str) -> str | None:
    """Text after the degree word: 'of Science in Computer Science, 2019' → 'Computer Science'."""
    if degree_token in _SHORT_DEGREE_FIELDS:
        return _SHORT_DEGREE_FIELDS[degree_token]
    rest = re.split(r"\s[-–—|]\s|[,;(|]|\d", after_degree)[0]
    tail = re.split(r"\b(?:in|of)\s+", rest)[-1]  # after the LAST "in"/"of"
    tail = re.sub(r"^(?:'s|degree|program)\b\s*", "", tail.strip(), flags=re.I).strip(" .-:")
    if not 2 <= len(tail) <= 60 or not tail[0].isalpha() or not tail[0].isupper():
        return None
    return tail


def _month_index(year: str, month: str | None, number: str | None) -> int:
    if month:
        index = _MONTHS[month[:3].lower()]
    elif number and 1 <= int(number) <= 12:
        index = int(number)
    else:
        index = 1
    return int(year) * 12 + index - 1


def extract_years_experience(
    text: str, sections: dict[str, list[str]], today: date
) -> dict[str, Any] | None:
    stated = [float(v) for v in _STATED_YEARS.findall(text) if 0 < float(v) <= 50]
    if stated:
        return {"value": max(stated), "method": "stated", "confidence": "medium"}

    lines = sections.get("experience") or [
        line for name, ls in sections.items() if name != "education" for line in ls
    ]
    now = today.year * 12 + today.month - 1
    intervals: list[tuple[int, int]] = []
    for line in lines:
        # Most specific pattern wins per line ("Mar 2019 – Present" must not also count as
        # the year-only range "2019 – Present").
        for pattern in _RANGE_PATTERNS:
            matches = list(pattern.finditer(line))
            for m in matches:
                g = m.groupdict()
                start = _month_index(g["y1"], g.get("m1"), g.get("n1"))
                end = now if g.get("now") else _month_index(g["y2"], g.get("m2"), g.get("n2"))
                if start <= end <= now:
                    intervals.append((start, end + 1))
            if matches:
                break
    if not intervals:
        return None
    merged: list[list[int]] = []
    for start, end in sorted(set(intervals)):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    months = sum(end - start for start, end in merged)
    return {"value": round(min(months / 12, 50), 1), "method": "date_ranges", "confidence": "low"}


def extract_summary(sections: dict[str, list[str]]) -> dict[str, str] | None:
    lines = sections.get("summary")
    if not lines:
        return None
    text = " ".join(lines)[:600].strip()
    return {"value": text, "confidence": "medium"} if text else None


# --- orchestration ---------------------------------------------------------------------------


def parse_resume(text: str, vocabulary: list[VocabularyTerm], today: date) -> dict[str, Any]:
    lines = [line for line in text.split("\n") if line.strip()]
    sections = split_sections(lines)
    titles = extract_job_titles(sections)
    education = extract_education(sections)
    years = extract_years_experience(text, sections, today)
    summary = extract_summary(sections)
    skills = extract_skills(text, vocabulary)
    result: dict[str, Any] = {
        "parser_version": PARSER_VERSION,
        "name": extract_name(sections.get("header", [])),
        "contact": extract_contacts(text),
        "job_titles": titles,
        "skills": skills,
        "education": education,
        "years_experience": years,
        "summary": summary,
        "warnings": _warnings(titles, skills, education, years),
    }
    result["draft_apply_payload"] = draft_apply_payload(result)
    return result


def _warnings(titles, skills, education, years) -> list[str]:
    warnings = [
        "These are automatic suggestions. Review and edit them before applying anything.",
        "Name and contact details are shown for your review only; they are never added to "
        "your profile.",
    ]
    if not skills:
        warnings.append("No known skills were recognised. Add skills manually.")
    if not titles:
        warnings.append("No job titles were recognised.")
    if years and years["method"] == "date_ranges":
        warnings.append(
            "Years of experience were estimated from date ranges and may include non-relevant "
            "roles. Please check before applying."
        )
    if education and education["in_progress"]:
        warnings.append("Your degree looks in progress; confirm the education level yourself.")
    return warnings


def draft_apply_payload(result: dict[str, Any]) -> dict[str, Any]:
    """A starting point for POST /me/resume/apply: medium/high confidence values only."""
    profile: dict[str, Any] = {}
    if result["job_titles"]:
        profile["current_title"] = result["job_titles"][0]
    education = result["education"]
    if education and education["confidence"] != "low":
        profile["education_level"] = education["level"]
        if education["field_of_study"]:
            profile["field_of_study"] = education["field_of_study"]
    years = result["years_experience"]
    if years and years["confidence"] != "low":
        profile["years_experience"] = years["value"]
    if result["summary"]:
        profile["summary"] = result["summary"]["value"]
    skills = [{"skill": s["skill"]} for s in result["skills"] if s["confidence"] == "high"]
    return {"profile": profile, "skills": skills}
