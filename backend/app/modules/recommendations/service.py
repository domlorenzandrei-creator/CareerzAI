"""Glue between storage and the pure engine. The ONLY profile used is the caller's own
(`user_id` comes from the verified token via the router)."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.jobs import service as jobs_service
from app.modules.jobs.schemas import SAMPLE_NOTICE, JobRead, JobSummary
from app.modules.profiles import service as profiles_service
from app.modules.recommendations import engine, repository, semantic
from app.modules.recommendations.models import FeedbackVerdict
from app.modules.recommendations.schemas import (
    FeedbackRead,
    FeedbackWrite,
    RecommendationDetail,
    RecommendationFilters,
    RecommendationPage,
    RecommendationSummary,
    SemanticStatusRead,
)
from app.modules.saved_jobs import service as saved_jobs_service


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
    feedback = repository.feedback_by_job(db, user_id)
    dismissed = {
        job_id for job_id, fb in feedback.items() if fb.verdict == FeedbackVerdict.NOT_RELEVANT
    }
    eligible_enough = [
        (job, ev)
        for job, ev in ranked
        if (filters.include_ineligible or ev.eligibility.status != "ineligible")
        and ev.compatibility.score >= filters.min_score
    ]
    selected = [
        (job, ev)
        for job, ev in eligible_enough
        if filters.include_dismissed or job.id not in dismissed
    ]
    page = selected[filters.offset : filters.offset + filters.limit]
    saved = saved_jobs_service.saved_job_ids(db, user_id, [job.id for job, _ in page])
    items = [
        RecommendationSummary.build(
            JobSummary.from_job(by_id[job.id]),
            ev,
            saved=job.id in saved,
            feedback=FeedbackRead.from_model(feedback[job.id]) if job.id in feedback else None,
        )
        for job, ev in page
    ]
    return RecommendationPage(
        items=items,
        total=len(selected),
        limit=filters.limit,
        offset=filters.offset,
        evaluated=len(facts),
        ineligible=ineligible,
        dismissed=len(eligible_enough) - len(selected),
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
    fb = repository.get_feedback(db, user_id, job_id)
    return RecommendationDetail.build(
        JobRead.from_job(job),
        evaluation,
        engine.SCORING_VERSION,
        SemanticStatusRead.from_result(sem),
        saved=bool(saved_jobs_service.saved_job_ids(db, user_id, [job_id])),
        feedback=FeedbackRead.from_model(fb) if fb else None,
    )


# --- feedback --------------------------------------------------------------------------------


def set_feedback(
    db: Session, user_id: uuid.UUID, job_id: uuid.UUID, data: FeedbackWrite
) -> FeedbackRead:
    """Record (or change) the caller's verdict on an active job. Scores are never changed."""
    jobs_service.get_job(db, job_id)  # active listings only; 404 otherwise
    repository.upsert_feedback(db, user_id, job_id, data.verdict, data.reason)
    db.commit()
    fb = repository.get_feedback(db, user_id, job_id)
    assert fb is not None
    db.refresh(fb)
    return FeedbackRead.from_model(fb)


def clear_feedback(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> None:
    if repository.delete_feedback(db, user_id, job_id) == 0:
        raise NotFoundError("No feedback for this job", code="feedback_not_found")
    db.commit()
