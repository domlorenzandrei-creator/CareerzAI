"""Candidate profile + skills business logic.

Every function takes the caller's `user_id` (from the verified token, via the router) and
only ever touches that user's rows.
"""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, UnprocessableError
from app.modules.profiles import repository
from app.modules.profiles.models import MAX_SKILLS_PER_PROFILE, CandidateProfile, ProfileSkill
from app.modules.profiles.schemas import (
    CandidateFacts,
    ProfileCreate,
    ProfileSkillCreate,
    ProfileSkillUpdate,
    ProfileUpdate,
    check_salary_pair,
)
from app.modules.skills import service as skills_service
from app.shared.embeddings import Embedder, content_hash
from app.shared.enums import CareerStage, ProficiencyLevel


def _profile_not_found() -> NotFoundError:
    return NotFoundError(
        "Profile not found. Create one with POST /api/v1/me/profile.", code="profile_not_found"
    )


def _skill_not_found() -> NotFoundError:
    return NotFoundError("Profile skill not found", code="profile_skill_not_found")


# --- profile ---------------------------------------------------------------------------------


def get_profile(db: Session, user_id: uuid.UUID) -> CandidateProfile:
    profile = repository.get_profile(db, user_id)
    if profile is None:
        raise _profile_not_found()
    return profile


def create_profile(db: Session, user_id: uuid.UUID, data: ProfileCreate) -> CandidateProfile:
    if repository.get_profile_id(db, user_id) is not None:
        raise ConflictError("Profile already exists; use PATCH to update it", code="profile_exists")
    db.add(CandidateProfile(user_id=user_id, **data.model_dump()))
    try:
        db.commit()
    except IntegrityError as exc:  # concurrent create for the same user
        db.rollback()
        raise ConflictError("Profile already exists", code="profile_exists") from exc
    return get_profile(db, user_id)


def update_profile(db: Session, user_id: uuid.UUID, data: ProfileUpdate) -> CandidateProfile:
    profile = get_profile(db, user_id)
    for name, value in data.changes().items():
        setattr(profile, name, value)
    # Validate the *merged* state: a PATCH may change only one of the salary pair.
    try:
        check_salary_pair(profile.desired_salary_min, profile.salary_currency)
    except ValueError as exc:
        db.rollback()
        raise UnprocessableError(str(exc), code="invalid_salary") from exc
    db.commit()
    return get_profile(db, user_id)


# --- skills ----------------------------------------------------------------------------------


def list_skills(db: Session, user_id: uuid.UUID) -> list[ProfileSkill]:
    if repository.get_profile_id(db, user_id) is None:
        raise _profile_not_found()
    return repository.list_skills(db, user_id)


def add_skill(db: Session, user_id: uuid.UUID, data: ProfileSkillCreate) -> ProfileSkill:
    profile_id = repository.get_profile_id(db, user_id)
    if profile_id is None:
        raise _profile_not_found()
    skill = skills_service.resolve_skill(db, data.skill)
    if repository.has_skill(db, profile_id, skill.id):
        raise ConflictError(f"'{skill.name}' is already in your profile", code="duplicate_skill")
    if repository.count_skills(db, profile_id) >= MAX_SKILLS_PER_PROFILE:
        raise UnprocessableError(
            f"A profile can have at most {MAX_SKILLS_PER_PROFILE} skills", code="too_many_skills"
        )

    entry = ProfileSkill(
        profile_id=profile_id,
        skill_id=skill.id,
        proficiency=int(data.proficiency),
        years_used=data.years_used,
    )
    db.add(entry)
    try:
        db.commit()
    except IntegrityError as exc:  # concurrent add of the same skill
        db.rollback()
        raise ConflictError(
            f"'{skill.name}' is already in your profile", code="duplicate_skill"
        ) from exc
    return _owned_skill_or_404(db, user_id, entry.id)


def update_skill(
    db: Session, user_id: uuid.UUID, profile_skill_id: uuid.UUID, data: ProfileSkillUpdate
) -> ProfileSkill:
    entry = _owned_skill_or_404(db, user_id, profile_skill_id)
    for name, value in data.changes().items():
        setattr(entry, name, value)
    db.commit()
    return _owned_skill_or_404(db, user_id, profile_skill_id)


def remove_skill(db: Session, user_id: uuid.UUID, profile_skill_id: uuid.UUID) -> None:
    entry = _owned_skill_or_404(db, user_id, profile_skill_id)
    db.delete(entry)
    db.commit()


def _owned_skill_or_404(
    db: Session, user_id: uuid.UUID, profile_skill_id: uuid.UUID
) -> ProfileSkill:
    entry = repository.get_owned_skill(db, user_id, profile_skill_id)
    if entry is None:
        raise _skill_not_found()
    return entry


# --- recommendation input --------------------------------------------------------------------


def to_candidate_facts(profile: CandidateProfile) -> CandidateFacts:
    text_parts = [
        profile.headline,
        profile.current_title,
        *profile.target_roles,
        profile.field_of_study,
        profile.summary,
    ]
    return CandidateFacts(
        career_stage=profile.career_stage,
        years_experience=float(profile.years_experience),
        education_level=profile.education_level,
        field_of_study=profile.field_of_study,
        location=profile.location,
        preferred_work_mode=profile.preferred_work_mode,
        desired_salary_min=profile.desired_salary_min,
        salary_currency=profile.salary_currency,
        current_title=profile.current_title,
        target_roles=tuple(profile.target_roles),
        skills={ps.skill.slug: ps.proficiency for ps in profile.skills},
        text="\n".join(p for p in text_parts if p),
    )


# --- applying user-approved data (e.g. from a resume) ----------------------------------------


def apply_approved_update(
    db: Session,
    user_id: uuid.UUID,
    *,
    career_stage: CareerStage | None,
    update: ProfileUpdate | None,
    skills: list[ProfileSkillCreate],
) -> dict:
    """Apply values the user explicitly approved, in ONE transaction (all or nothing).

    - Creates the profile only if it doesn't exist (needs `career_stage`).
    - Changes only the profile fields present in `update` (PATCH semantics).
    - Adds skills that aren't in the profile yet; never changes or removes existing skills.
    """
    try:
        profile = repository.get_profile(db, user_id)
        created = profile is None
        if profile is None:
            if career_stage is None:
                raise UnprocessableError(
                    "You don't have a profile yet: include career_stage to create one.",
                    code="career_stage_required",
                )
            profile = CandidateProfile(user_id=user_id, career_stage=career_stage)
            db.add(profile)
            db.flush()

        applied = []
        for name, value in (update.changes() if update else {}).items():
            setattr(profile, name, value)
            applied.append(name)
        try:
            check_salary_pair(profile.desired_salary_min, profile.salary_currency)
        except ValueError as exc:
            raise UnprocessableError(str(exc), code="invalid_salary") from exc

        existing = {ps.skill_id for ps in profile.skills} if not created else set()
        added, present = [], []
        for item in skills:
            skill = skills_service.resolve_skill(db, item.skill)
            if skill.id in existing:
                if skill.slug not in present:
                    present.append(skill.slug)
                continue
            existing.add(skill.id)
            added.append(skill.slug)
            db.add(
                ProfileSkill(
                    profile_id=profile.id,
                    skill_id=skill.id,
                    proficiency=int(item.proficiency),
                    years_used=item.years_used,
                )
            )
        if repository.count_skills(db, profile.id) + len(added) > MAX_SKILLS_PER_PROFILE:
            raise UnprocessableError(
                f"A profile can have at most {MAX_SKILLS_PER_PROFILE} skills",
                code="too_many_skills",
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "profile_created": created,
        "applied_fields": sorted(applied) + (["career_stage"] if created else []),
        "skills_added": added,
        "skills_already_present": present,
        "profile": get_profile(db, user_id),
    }


# --- semantic embedding (caller's own profile only) ------------------------------------------


def candidate_embedding_text(profile: CandidateProfile) -> str:
    """What the model 'reads' for a candidate: direction first, then background and skills.
    Career stage, salary and location are left out on purpose (rules handle those)."""
    skills = sorted(
        f"{ps.skill.name} ({ProficiencyLevel(ps.proficiency).name.lower()})"
        for ps in profile.skills
    )
    parts = [
        f"Target roles: {', '.join(profile.target_roles)}." if profile.target_roles else "",
        f"Current role: {profile.current_title}." if profile.current_title else "",
        f"Headline: {profile.headline}." if profile.headline else "",
        f"Field of study: {profile.field_of_study}." if profile.field_of_study else "",
        f"Skills: {', '.join(skills)}." if skills else "",
        profile.summary or "",
    ]
    return " ".join(p for p in parts if p)


def get_profile_embedding(
    db: Session, user_id: uuid.UUID, embedder: Embedder
) -> list[float] | None:
    """The caller's profile vector: reused while the profile text is unchanged, recomputed
    (and stored) when it changes. None when the profile has no text to embed yet.

    Raises EmbeddingUnavailableError if the model isn't ready and a new vector is needed.
    """
    profile = get_profile(db, user_id)  # scoped to the caller; 404 if no profile
    text = candidate_embedding_text(profile)
    if not text:
        return None
    digest = content_hash(embedder.model_name, text)
    stored = repository.get_embedding(db, profile.id, embedder.model_name)
    if stored is not None and stored.content_hash == digest:
        return [float(x) for x in stored.embedding]
    vector = embedder.embed([text])[0]
    repository.upsert_embedding(db, profile.id, embedder.model_name, digest, vector)
    db.commit()
    return vector


def get_candidate_facts(db: Session, user_id: uuid.UUID) -> CandidateFacts:
    return to_candidate_facts(get_profile(db, user_id))
