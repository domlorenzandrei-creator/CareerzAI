"""Fixed wording used in generated sample listings.

Kept separate so the embedding text builder can strip it: boilerplate shared by every sample job
would make all jobs look alike to the language model (it inflated unrelated similarities to
~0.45 before being removed).
"""

from app.shared.enums import SeniorityLevel

RESPONSIBILITIES_HEADING = "What you'll do:"

SAMPLE_FOOTER = (
    "This is a sample listing generated for the CareerMatch demo. It is not a real job opening."
)
SENIORITY_TEXT = {
    SeniorityLevel.INTERN: "Internship for current students: you'll be paired with a mentor and "
    "learn on real tasks. No prior professional experience required.",
    SeniorityLevel.ENTRY: "Junior role, great for fresh graduates and career shifters with solid "
    "fundamentals and a portfolio of projects.",
    SeniorityLevel.MID: "Mid-level role: you work independently on features end to end and help "
    "review teammates' work.",
    SeniorityLevel.SENIOR: "Senior role: you lead technical decisions, mentor others, and own "
    "reliability and quality for your area.",
    SeniorityLevel.LEAD: "Lead role: you guide a small team, set technical direction, and partner "
    "with stakeholders on priorities.",
}

BOILERPLATE_PARAGRAPHS = frozenset({SAMPLE_FOOTER, *SENIORITY_TEXT.values()})
