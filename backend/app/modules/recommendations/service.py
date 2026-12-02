"""Glue between storage and the pure engine. The ONLY profile used is the caller's own
(`user_id` comes from the verified token via the router)."""

import uuid

from sqlalchemy.orm import Session

from app.modules.jobs import service as jobs_service
from app.modules.jobs.schemas import SAMPLE_NOTICE, JobRead, JobSummary
from app.modules.profiles import service as profiles_service
from app.modules.recommendations import engine, semantic
from app.modules.recommendations.schemas import (
    RecommendationDetail,
    RecommendationFilters,
    RecommendationPage,
    RecommendationSummary,
    SemanticStatusRead,
)


def recommend(
    db: Session, user_id: uuid.UUID, filters: RecommendationFilters
) -> RecommendationPage:
    candidate = profiles_service.get_candidate_facts(db, user_id)  # 404 if no profile
    jobs = jobs_service.list_jobs_for_matching(db, filters.category, filters.work_mode)
    by_id = {job.id: job for job in jobs}
    facts = [jobs_service.to_job_facts(job) for job in jobs]
    sem = semantic.compute(db, user_id, jobs)

    ranked = engine.rank(candidate, facts, include_ineligible=True, signals_by_job=sem.signals())
    ineligible = sum(1 for _, ev in ranked if ev.eligibility.status == "ineligible")
    selected = [
        (job, ev)
        for job, ev in ranked
        if (filters.include_ineligible or ev.eligibility.status != "ineligible")
        and ev.compatibility.score >= filters.min_score
    ]
    page = selected[filters.offset : filters.offset + filters.limit]
    items = [
        RecommendationSummary.build(JobSummary.from_job(by_id[job.id]), ev) for job, ev in page
    ]
    return RecommendationPage(
        items=items,
        total=len(selected),
        limit=filters.limit,
        offset=filters.offset,
        evaluated=len(facts),
        ineligible=ineligible,
        scoring_version=engine.SCORING_VERSION,
        semantic=SemanticStatusRead.from_result(sem),
        notice=SAMPLE_NOTICE if any(by_id[job.id].is_sample for job, _ in page) else None,
    )


def explain(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> RecommendationDetail:
    """Full breakdown for one active job, whether or not it is eligible."""
    candidate = profiles_service.get_candidate_facts(db, user_id)
    job = jobs_service.get_job(db, job_id)  # active only; 404 otherwise
    sem = semantic.compute(db, user_id, [job])
    evaluation = engine.evaluate(
        candidate, jobs_service.to_job_facts(job), signals=sem.signals().get(job.id)
    )
    return RecommendationDetail.build(
        JobRead.from_job(job),
        evaluation,
        engine.SCORING_VERSION,
        SemanticStatusRead.from_result(sem),
    )
