"""Career roles (public reference data) and career-fit recommendations for the caller.

The only profile ever scored is the caller's own (`user_id` from the verified token).
"""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.career_paths import engine, semantic
from app.modules.career_paths.catalog import CareerRoleEntry, get_catalog, get_role_facts
from app.modules.career_paths.schemas import (
    CareerRecommendationDetail,
    CareerRecommendationFilters,
    CareerRecommendationPage,
    CareerRecommendationSummary,
    CareerRoleRead,
    CareerRoleSummary,
    CareerSemanticRead,
    RoleFilters,
    RolePage,
)
from app.modules.profiles import service as profiles_service
from app.modules.skills import service as skills_service


def _role_not_found() -> NotFoundError:
    return NotFoundError("Career role not found", code="career_role_not_found")


def _role_names() -> dict[str, str]:
    return {r.slug: r.name for r in get_catalog().roles}


def _matches_query(role: CareerRoleEntry, q: str) -> bool:
    needle = engine.normalize(q)
    haystack = engine.normalize(" ".join([role.name, *role.aliases, role.summary]))
    return f" {needle} " in f" {haystack} " or needle in engine.normalize(role.name)


def list_roles(db: Session, filters: RoleFilters) -> RolePage:
    roles = [
        r
        for r in get_catalog().roles
        if (not filters.category or r.category in filters.category)
        and (not filters.q or not filters.q.strip() or _matches_query(r, filters.q))
    ]
    roles.sort(key=lambda r: (r.name, r.slug))
    names = skills_service.names_by_slug(db)
    page = roles[filters.offset : filters.offset + filters.limit]
    return RolePage(
        items=[CareerRoleSummary.build(r, names) for r in page],
        total=len(roles),
        limit=filters.limit,
        offset=filters.offset,
    )


def get_role(db: Session, slug: str) -> CareerRoleRead:
    role = get_catalog().get(slug)
    if role is None:
        raise _role_not_found()
    return CareerRoleRead.build(role, skills_service.names_by_slug(db), _role_names())


def _ranked(db: Session, user_id: uuid.UUID):
    candidate = profiles_service.get_candidate_facts(db, user_id)  # 404 if no profile
    names = skills_service.names_by_slug(db)
    sem = semantic.compute(db, user_id, names)
    ranked = engine.rank(candidate, get_role_facts(), names, sem.similarities)
    return ranked, names, CareerSemanticRead.from_result(sem)


def recommend(
    db: Session, user_id: uuid.UUID, filters: CareerRecommendationFilters
) -> CareerRecommendationPage:
    ranked, names, sem = _ranked(db, user_id)
    catalog = get_catalog()
    selected = [
        (role, ev)
        for role, ev in ranked
        if not filters.category or role.category in {c.value for c in filters.category}
    ]
    page = selected[filters.offset : filters.offset + filters.limit]
    items = [
        CareerRecommendationSummary.build(
            CareerRoleSummary.build(catalog.get(role.slug), names), ev, names
        )
        for role, ev in page
    ]
    return CareerRecommendationPage(
        items=items,
        total=len(selected),
        limit=filters.limit,
        offset=filters.offset,
        evaluated=len(ranked),
        data_completeness=round(max((ev.data_completeness for _, ev in ranked), default=0), 3),
        semantic=sem,
    )


def explain(db: Session, user_id: uuid.UUID, slug: str) -> CareerRecommendationDetail:
    role = get_catalog().get(slug)
    if role is None:
        raise _role_not_found()
    # The whole catalogue is ranked so a better-fitting stepping stone can be attached.
    ranked, names, sem = _ranked(db, user_id)
    evaluation = next(ev for r, ev in ranked if r.slug == slug)
    return CareerRecommendationDetail.build(
        CareerRoleRead.build(role, names, _role_names()), evaluation, names, sem
    )
