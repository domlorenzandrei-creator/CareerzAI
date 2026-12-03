"""Resume upload → review → apply → delete, through the real API, DB and temp file storage."""

import logging
import os
import time
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.profiles.models import CandidateProfile
from app.modules.resumes.models import Resume
from app.modules.resumes.service import sweep_orphan_files
from app.modules.resumes.storage import LocalResumeStorage
from app.modules.skills.service import load_seed_file, seed_skills
from app.modules.users.models import User
from app.modules.users.service import purge_expired_guests
from tests.conftest import register_and_login
from tests.resume_files import (
    DOCX_MIME,
    PDF_MIME,
    SECRET_MARKERS,
    blank_pdf,
    encrypted_pdf,
    sample_docx,
    sample_pdf,
)

RESUME = "/api/v1/me/resume"
PROFILE = "/api/v1/me/profile"


@pytest.fixture
def vocabulary(db_session: Session) -> None:
    seed_skills(db_session, load_seed_file())


def upload(client, headers, data=None, name="My CV.pdf", mime=PDF_MIME):
    data = sample_pdf() if data is None else data
    return client.put(RESUME, files={"file": (name, data, mime)}, headers=headers)


def count(db: Session, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where))


def resume_row(db: Session, email: str) -> Resume | None:
    return db.scalar(
        select(Resume).join(User, User.id == Resume.user_id).where(User.email == email)
    )


# --- upload & review -------------------------------------------------------------------------


UPLOAD_CASES = [
    ("Résumé 2026.pdf", PDF_MIME, sample_pdf, "pdf", 1),
    ("cv.docx", DOCX_MIME, sample_docx, "docx", None),
]


@pytest.mark.parametrize(("name", "mime", "make", "fmt", "pages"), UPLOAD_CASES)
def test_upload_returns_metadata_and_suggestions_without_touching_the_profile(
    client: TestClient,
    db_session: Session,
    vocabulary,
    resume_storage,
    name,
    mime,
    make,
    fmt,
    pages,
) -> None:
    headers = register_and_login(client, "up@example.com")
    # Build the file once: DOCX (ZIP) headers embed a timestamp, so two builds can differ.
    data = make()
    r = upload(client, headers, data, name, mime)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["replaced"] is False
    meta = body["resume"]
    assert (meta["format"], meta["content_type"], meta["page_count"]) == (fmt, mime, pages)
    assert meta["filename"] == name
    assert meta["size_bytes"] == len(data)
    assert meta["extraction"]["status"] == "succeeded"
    assert meta["applied_at"] is None

    review = body["review"]
    assert "not verified" in review["notice"]
    suggestions = review["suggestions"]
    assert suggestions["job_titles"][0] == "Backend Developer"
    assert "python" in {s["skill"] for s in suggestions["skills"]}
    assert suggestions["education"]["field_of_study"] == "Computer Science"

    # Nothing was applied: no profile was created.
    assert client.get(PROFILE, headers=headers).status_code == 404
    # The file is in private storage under a generated name.
    row = resume_row(db_session, "up@example.com")
    assert resume_storage.read(row.storage_key) == data
    assert row.storage_key.endswith(f".{fmt}") and "CV" not in row.storage_key


def test_metadata_and_extraction_endpoints(client: TestClient, vocabulary) -> None:
    headers = register_and_login(client, "meta@example.com")
    upload(client, headers)
    meta = client.get(RESUME, headers=headers).json()
    assert meta["extraction"]["text_characters"] > 100
    review = client.get(f"{RESUME}/extraction", headers=headers).json()
    assert review["status"] == "succeeded"
    assert review["suggestions"]["draft_apply_payload"]["profile"]["current_title"] == (
        "Backend Developer"
    )


def test_responses_never_expose_paths_keys_or_raw_text(
    client: TestClient, db_session: Session, vocabulary, resume_storage
) -> None:
    headers = register_and_login(client, "nopath@example.com")
    bodies = [upload(client, headers).text, client.get(RESUME, headers=headers).text]
    key = resume_row(db_session, "nopath@example.com").storage_key
    for text in bodies:
        assert key not in text
        assert str(resume_storage.base_dir) not in text
        assert "storage_key" not in text and "sha256" not in text
        assert "Built REST APIs with FastAPI" not in text  # extracted raw text isn't returned


def test_scanned_pdf_is_stored_with_no_text_status(client: TestClient, vocabulary) -> None:
    headers = register_and_login(client, "scan@example.com")
    body = upload(client, headers, blank_pdf()).json()
    assert body["resume"]["extraction"]["status"] == "no_text"
    assert body["resume"]["extraction"]["error_code"] == "no_text_layer"
    assert "OCR" in body["resume"]["extraction"]["message"]
    assert body["review"]["suggestions"] is None


def test_replacing_a_resume_removes_the_old_file(
    client: TestClient, db_session: Session, vocabulary, resume_storage
) -> None:
    headers = register_and_login(client, "replace@example.com")
    upload(client, headers)
    first = resume_row(db_session, "replace@example.com")
    first_id, first_key = first.id, first.storage_key

    r = upload(client, headers, sample_docx(), "new.docx", DOCX_MIME)
    assert r.json()["replaced"] is True
    db_session.expire_all()
    second = resume_row(db_session, "replace@example.com")
    assert second.id == first_id  # one resume per user, updated in place
    assert second.storage_key != first_key
    assert resume_storage.list_keys() == [second.storage_key]  # old file deleted
    assert count(db_session, Resume) == 1


def test_download_own_file_with_safe_headers(client: TestClient, vocabulary) -> None:
    headers = register_and_login(client, "dl@example.com")
    upload(client, headers, name="Juan Dela Cruz.pdf")
    r = client.get(f"{RESUME}/file", headers=headers)
    assert r.status_code == 200
    assert r.content == sample_pdf()
    assert r.headers["content-type"] == PDF_MIME
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in r.headers["cache-control"]
    assert 'filename="resume.pdf"' in r.headers["content-disposition"]
    assert "Juan" not in r.headers["content-disposition"]


def test_missing_stored_file_is_reported_without_details(
    client: TestClient, db_session: Session, vocabulary, resume_storage
) -> None:
    headers = register_and_login(client, "lost@example.com")
    upload(client, headers)
    resume_storage.delete(resume_row(db_session, "lost@example.com").storage_key)
    r = client.get(f"{RESUME}/file", headers=headers)
    assert r.status_code == 404
    assert r.json()["code"] == "resume_file_missing"
    assert str(resume_storage.base_dir) not in r.text


# --- rejected uploads ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "mime", "data", "status", "code"),
    [
        ("cv.pdf", PDF_MIME, b"", 422, "empty_file"),
        ("cv.txt", "text/plain", b"plain text resume", 415, "unsupported_file_type"),
        ("cv.pdf", "image/png", sample_pdf(), 415, "mime_type_mismatch"),
        ("cv.pdf", PDF_MIME, b"MZ\x90\x00 executable", 422, "invalid_file_content"),
        ("cv.pdf", PDF_MIME, b"%PDF-1.7\nbroken", 422, "malformed_file"),
        ("cv.pdf", PDF_MIME, encrypted_pdf(), 422, "encrypted_pdf"),
    ],
)
def test_bad_uploads_are_rejected_and_nothing_is_stored(
    client: TestClient, db_session: Session, resume_storage, name, mime, data, status, code
) -> None:
    headers = register_and_login(client, "bad@example.com")
    r = upload(client, headers, data, name, mime)
    assert r.status_code == status, r.text
    assert r.json()["code"] == code
    assert set(r.json()) == {"detail", "code"}
    assert count(db_session, Resume) == 0
    assert resume_storage.list_keys() == []


def test_file_over_the_limit_is_rejected(client: TestClient, resume_storage) -> None:
    headers = register_and_login(client, "big@example.com")
    too_big = b"%PDF-1.4\n" + b"0" * get_settings().resume_max_bytes
    r = upload(client, headers, too_big)
    assert r.status_code == 413
    assert r.json()["code"] == "file_too_large"
    assert resume_storage.list_keys() == []


def test_huge_request_is_refused_before_parsing(client: TestClient) -> None:
    headers = register_and_login(client, "huge@example.com")
    huge = b"0" * (get_settings().max_request_bytes + 1)
    r = upload(client, headers, huge)
    assert r.status_code == 413
    assert r.json() == {"detail": "Request body is too large", "code": "request_too_large"}


def test_missing_file_field(client: TestClient) -> None:
    headers = register_and_login(client, "nofile@example.com")
    r = client.put(RESUME, data={"other": "x"}, headers=headers)
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"


# --- apply -----------------------------------------------------------------------------------


def test_apply_requires_a_resume(client: TestClient) -> None:
    headers = register_and_login(client, "noresume@example.com")
    r = client.post(f"{RESUME}/apply", json={"career_stage": "student"}, headers=headers)
    assert r.status_code == 404
    assert r.json()["code"] == "resume_not_found"


def test_apply_creates_profile_from_approved_values_only(client: TestClient, vocabulary) -> None:
    headers = register_and_login(client, "apply@example.com")
    draft = upload(client, headers).json()["review"]["suggestions"]["draft_apply_payload"]

    # Without a profile, career_stage is required.
    r = client.post(f"{RESUME}/apply", json=draft, headers=headers)
    assert r.status_code == 422
    assert r.json()["code"] == "career_stage_required"

    # The user edits the draft (changes the title, keeps two skills) and approves it.
    approved = {
        "career_stage": "experienced",
        "profile": draft["profile"] | {"current_title": "Senior Backend Developer"},
        "skills": [{"skill": "python", "proficiency": 4}, {"skill": "postgres"}],
    }
    r = client.post(f"{RESUME}/apply", json=approved, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["profile_created"] is True
    assert "career_stage" in body["applied_fields"] and "current_title" in body["applied_fields"]
    assert body["skills_added"] == ["python", "postgresql"]
    profile = body["profile"]
    assert profile["current_title"] == "Senior Backend Developer"
    assert profile["education_level"] == "bachelor"
    assert {(s["skill"]["slug"], s["proficiency"]) for s in profile["skills"]} == {
        ("python", 4),
        ("postgresql", 3),
    }
    assert client.get(RESUME, headers=headers).json()["applied_at"] is not None


def test_apply_never_overwrites_what_was_not_sent(client: TestClient, vocabulary) -> None:
    headers = register_and_login(client, "keep@example.com")
    client.post(
        PROFILE,
        json={"career_stage": "career_shifter", "location": "Cebu", "summary": "My own words."},
        headers=headers,
    )
    client.post(f"{PROFILE}/skills", json={"skill": "python", "proficiency": 5}, headers=headers)
    upload(client, headers)

    r = client.post(
        f"{RESUME}/apply",
        json={"profile": {"current_title": "Backend Developer"},
              "skills": [{"skill": "python", "proficiency": 1}, {"skill": "docker"}]},
        headers=headers,
    )  # fmt: skip
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["applied_fields"] == ["current_title"]
    assert body["skills_already_present"] == ["python"]
    assert body["skills_added"] == ["docker"]
    profile = body["profile"]
    assert (profile["summary"], profile["location"]) == ("My own words.", "Cebu")  # untouched
    assert profile["career_stage"] == "career_shifter"
    python = next(s for s in profile["skills"] if s["skill"]["slug"] == "python")
    assert python["proficiency"] == 5  # existing skill not downgraded


def test_apply_is_all_or_nothing(client: TestClient, db_session: Session, vocabulary) -> None:
    headers = register_and_login(client, "atomic@example.com")
    upload(client, headers)
    r = client.post(
        f"{RESUME}/apply",
        json={"career_stage": "student", "profile": {"current_title": "X"},
              "skills": [{"skill": "python"}, {"skill": "time travel"}]},
        headers=headers,
    )  # fmt: skip
    assert r.status_code == 422
    assert r.json()["code"] == "unknown_skill"
    assert count(db_session, CandidateProfile) == 0  # nothing partially applied


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id": str(uuid.uuid4()), "career_stage": "student"},
        {"profile": {"user_id": str(uuid.uuid4())}},
        {"career_stage": "student", "profile": {"years_experience": 99}},
        {"career_stage": "student", "skills": [{"skill": "python", "proficiency": 9}]},
        {"career_stage": "student", "name": "Juan"},  # name/contact can't be applied
    ],
)
def test_apply_validation(client: TestClient, vocabulary, payload) -> None:
    headers = register_and_login(client, "applyval@example.com")
    upload(client, headers)
    r = client.post(f"{RESUME}/apply", json=payload, headers=headers)
    assert r.status_code == 422


def test_applied_profile_feeds_recommendations(client: TestClient, vocabulary) -> None:
    headers = register_and_login(client, "recs@example.com")
    upload(client, headers)
    client.post(
        f"{RESUME}/apply",
        json={"career_stage": "fresh_graduate", "skills": [{"skill": "python"}]},
        headers=headers,
    )
    r = client.get("/api/v1/me/recommendations", headers=headers)
    assert r.status_code == 200
    assert r.json()["semantic"]["status"] == "disabled"  # behaviour unchanged in tests


# --- delete & ownership ----------------------------------------------------------------------


def test_delete_resume(client: TestClient, db_session: Session, vocabulary, resume_storage) -> None:
    headers = register_and_login(client, "del@example.com")
    upload(client, headers)
    assert client.delete(RESUME, headers=headers).status_code == 204
    assert resume_storage.list_keys() == []
    assert count(db_session, Resume) == 0
    for method, url in [("GET", RESUME), ("GET", f"{RESUME}/file"), ("DELETE", RESUME)]:
        r = client.request(method, url, headers=headers)
        assert r.status_code == 404
        assert r.json()["code"] == "resume_not_found"


def test_users_only_ever_reach_their_own_resume(
    client: TestClient, db_session: Session, vocabulary, resume_storage
) -> None:
    alice = register_and_login(client, "alice@example.com")
    bob = register_and_login(client, "bob@example.com")
    upload(client, alice)
    alice_key = resume_row(db_session, "alice@example.com").storage_key
    alice_id = client.get("/api/v1/me", headers=alice).json()["id"]

    # Bob sees nothing of Alice's, whatever he passes along.
    for url in (RESUME, f"{RESUME}/extraction", f"{RESUME}/file"):
        r = client.get(url, params={"user_id": alice_id}, headers=bob)
        assert r.status_code == 404
        assert "Juan" not in r.text
    assert client.delete(RESUME, headers=bob).status_code == 404
    r = client.post(f"{RESUME}/apply", json={"career_stage": "student"}, headers=bob)
    assert r.status_code == 404

    # Bob's own upload creates HIS resume; Alice's is untouched.
    upload(client, bob, sample_docx(), "bob.docx", DOCX_MIME)
    db_session.expire_all()
    assert resume_row(db_session, "alice@example.com").storage_key == alice_key
    assert resume_storage.read(alice_key) == sample_pdf()
    assert client.get(f"{RESUME}/file", headers=alice).content == sample_pdf()
    assert count(db_session, Resume) == 2


def test_deleting_the_account_removes_resume_file_and_data(
    client: TestClient, db_session: Session, vocabulary, resume_storage
) -> None:
    headers = register_and_login(client, "leaver@example.com")
    upload(client, headers)
    client.post(f"{RESUME}/apply", json={"career_stage": "student"}, headers=headers)

    assert client.delete("/api/v1/me", headers=headers).status_code == 204
    assert client.get("/api/v1/me", headers=headers).status_code == 401  # token now useless
    assert count(db_session, User, User.email == "leaver@example.com") == 0
    assert count(db_session, Resume) == 0
    assert count(db_session, CandidateProfile) == 0
    assert resume_storage.list_keys() == []


def test_expired_guest_purge_removes_their_resume_files(
    client: TestClient, db_session: Session, vocabulary, resume_storage
) -> None:
    guest = client.post("/api/v1/auth/guest").json()
    headers = {"Authorization": f"Bearer {guest['access_token']}"}
    upload(client, headers)
    keeper = register_and_login(client, "stay@example.com")
    upload(client, keeper, sample_docx(), "k.docx", DOCX_MIME)

    db_session.get(User, uuid.UUID(guest["user"]["id"])).expires_at = datetime.now(UTC) - timedelta(
        minutes=1
    )
    db_session.commit()
    assert purge_expired_guests(db_session) == 1
    assert count(db_session, Resume) == 1
    assert resume_storage.list_keys() == [resume_row(db_session, "stay@example.com").storage_key]


def test_orphan_sweeper_removes_only_old_unreferenced_files(
    client: TestClient, db_session: Session, vocabulary, resume_storage: LocalResumeStorage
) -> None:
    headers = register_and_login(client, "sweep@example.com")
    upload(client, headers)
    kept = resume_row(db_session, "sweep@example.com").storage_key
    orphan = resume_storage.save(b"%PDF-left behind", "pdf")
    fresh_orphan = resume_storage.save(b"%PDF-in flight", "pdf")
    old = time.time() - 7200
    for key in (kept, orphan):
        os.utime(resume_storage.file_path(key), (old, old))

    assert sweep_orphan_files(db_session, dry_run=True) == [orphan]
    assert resume_storage.exists(orphan)
    assert sweep_orphan_files(db_session) == [orphan]
    assert sorted(resume_storage.list_keys()) == sorted([kept, fresh_orphan])


# --- privacy in logs and errors --------------------------------------------------------------


def test_resume_contents_never_reach_logs_or_errors(client: TestClient, vocabulary, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    headers = register_and_login(client, "private@example.com")
    responses = [
        upload(client, headers, name="Juan Dela Cruz CV.pdf"),
        upload(client, headers, b"%PDF-1.4 Juan Dela Cruz broken", "Juan Dela Cruz CV.pdf"),
        upload(client, headers, sample_pdf(), "Juan Dela Cruz CV.pdf", "text/html"),
        client.post(
            f"{RESUME}/apply", json={"skills": [{"skill": "Juan Dela Cruz"}]}, headers=headers
        ),
    ]
    assert "Resume stored" in caplog.text  # events are logged, contents are not
    for marker in [*SECRET_MARKERS, "Juan Dela Cruz CV"]:
        assert marker not in caplog.text
    for r in responses[1:3]:
        assert "Juan" not in r.text  # error bodies never echo filenames or content
