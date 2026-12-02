"""Hard eligibility rules, kept separate from compatibility scoring.

- ineligible: a hard requirement clearly isn't met (the job is hidden from recommendations
  unless explicitly requested, and the reasons say exactly why).
- stretch:    eligible, but with notable gaps (some required skills missing, slightly short
  on experience, or one seniority step up). Shown, labelled as a stretch.
- eligible:   meets the listing's hard requirements as far as the profile shows.

Unknown information never makes a job ineligible.
"""

from app.modules.recommendations.engine.components import (
    effective_years,
    job_level_above,
    required_coverage,
    with_article,
)
from app.modules.recommendations.engine.config import SENIORITY_LEVEL, ScoringConfig
from app.modules.recommendations.engine.results import Eligibility, Reason
from app.shared.enums import EmploymentType
from app.shared.facts import CandidateFacts, JobFacts


def _stage(candidate: CandidateFacts) -> str:
    return candidate.career_stage.value.replace("_", " ")


def check_eligibility(
    candidate: CandidateFacts, job: JobFacts, config: ScoringConfig
) -> Eligibility:
    hard: list[Reason] = []
    stretch: list[Reason] = []
    info: list[Reason] = []
    eff = effective_years(candidate, job, config)
    required = job.min_years_experience
    level = with_article(f"{job.seniority.value}-level")

    if (
        job.employment_type is EmploymentType.INTERNSHIP
        and candidate.career_stage not in config.internship_stages
    ):
        hard.append(
            Reason(
                "internship_stage",
                "Internships are generally limited to current students and recent graduates.",
            )
        )

    cap = SENIORITY_LEVEL[config.max_seniority[candidate.career_stage]]
    if SENIORITY_LEVEL[job.seniority] > cap and eff < required:
        hard.append(
            Reason(
                "seniority_out_of_reach",
                f"{level} role is beyond the {_stage(candidate)} stage without "
                f"{required:g} years of relevant experience.",
            )
        )

    gap = required - eff
    tolerance = config.experience_tolerance_years[candidate.career_stage]
    if gap > tolerance:
        hard.append(
            Reason(
                "experience_gap",
                f"Asks for {required:g} years; you have about {eff:.1f}, "
                f"more than {tolerance:g} years short.",
            )
        )
    elif gap > 0:
        stretch.append(
            Reason(
                "experience_short",
                f"About {gap:.1f} years short of the {required:g} years asked for.",
            )
        )

    coverage = required_coverage(candidate, job)
    if coverage is None:
        if job.required_skills:
            info.append(
                Reason("skills_not_compared", "Skills weren't compared: your profile has none.")
            )
    elif coverage == 0:
        names = ", ".join(sorted(job.skill_names.get(s, s) for s in job.required_skills))
        hard.append(
            Reason("no_required_skills", f"You don't list any of the required skills: {names}.")
        )
    elif coverage < 1:
        missing = job.required_skills.keys() - candidate.skills.keys()
        names = ", ".join(sorted(job.skill_names.get(s, s) for s in missing))
        stretch.append(
            Reason(
                "missing_required_skills",
                f"Missing {len(missing)} of {len(job.required_skills)} required skills: {names}.",
            )
        )

    already_blocked = any(r.code == "seniority_out_of_reach" for r in hard)
    if not already_blocked and job_level_above(candidate, job, config) > 0.5:
        stretch.append(Reason("seniority_step_up", f"{level} role is a step up from your stage."))

    if hard:
        return Eligibility("ineligible", tuple(hard))
    if stretch:
        return Eligibility("stretch", tuple(stretch + info))
    return Eligibility(
        "eligible",
        (Reason("meets_requirements", "You meet this listing's stated requirements."), *info),
    )
