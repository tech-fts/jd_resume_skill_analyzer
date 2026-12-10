"""End-to-end API tests use a real temporary SQLite database."""

from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.core.config import BackendSettings, ParsingSettings
from app.main import create_app


KEY = "first-test-key-with-more-than-24-characters"
OTHER_KEY = "second-test-key-with-more-than-24-characters"
HEADERS = {"Authorization": "Bearer " + KEY}
OTHER_HEADERS = {"Authorization": "Bearer " + OTHER_KEY}


@pytest.fixture
def settings(tmp_path):
    return BackendSettings(database_path=tmp_path / "test.db", api_keys=[KEY, OTHER_KEY])


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings, ParsingSettings())) as client:
        yield client


def create_pair(client):
    resume = client.post("/resumes", headers=HEADERS, json={"text": "Name: Jane Doe\nSkills: Python"})
    job = client.post("/jobs", headers=HEADERS, json={"text": "Requirements: Python, Docker"})
    assert resume.status_code == job.status_code == 201
    return resume.json()["id"], job.json()["id"]


def test_auth_and_summary(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/dashboard").status_code == 401
    assert client.get("/dashboard", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/dashboard", headers=HEADERS).json() == {"resumes": 0, "jobs": 0, "analyses": 0}


def test_parse_save_analyze_rank_and_delete(client):
    resume_id, job_id = create_pair(client)
    body = {"resume_id": resume_id, "job_id": job_id, "as_of": "2026-12-10"}
    response = client.post("/analyses", headers=HEADERS, json=body)
    assert response.status_code == 201
    saved = response.json()
    assert saved["data"]["overall_score"] == 50
    assert client.get("/analyses/" + saved["id"], headers=HEADERS).json() == saved
    ranking = client.post("/analyses/rank", headers=HEADERS,
                          json={"job_id": job_id, "resume_ids": [resume_id]})
    assert ranking.status_code == 200
    assert ranking.json()[0]["rank"] == 1
    assert ranking.json()[0]["analysis"]["overall_score"] == 50
    assert client.get("/dashboard", headers=HEADERS).json() == {"resumes": 1, "jobs": 1, "analyses": 1}
    assert client.delete("/resumes/" + resume_id, headers=HEADERS).status_code == 204
    assert client.get("/analyses/" + saved["id"], headers=HEADERS).status_code == 404
    assert client.get("/dashboard", headers=HEADERS).json()["analyses"] == 0


def test_data_survives_restart(settings):
    with TestClient(create_app(settings, ParsingSettings())) as client:
        resume_id, _ = create_pair(client)
    with TestClient(create_app(settings, ParsingSettings())) as client:
        assert client.get("/resumes/" + resume_id, headers=HEADERS).status_code == 200


def test_keys_cannot_read_delete_or_analyze_other_data(client):
    resume_id, job_id = create_pair(client)
    for path in ["/resumes/" + resume_id, "/jobs/" + job_id]:
        assert client.get(path, headers=OTHER_HEADERS).status_code == 404
        assert client.delete(path, headers=OTHER_HEADERS).status_code == 404
    assert client.get("/resumes", headers=OTHER_HEADERS).json() == []
    assert client.get("/dashboard", headers=OTHER_HEADERS).json() == {"resumes": 0, "jobs": 0, "analyses": 0}
    assert client.post("/analyses", headers=OTHER_HEADERS,
                       json={"resume_id": resume_id, "job_id": job_id}).status_code == 404
    assert client.post("/analyses/rank", headers=OTHER_HEADERS,
                       json={"job_id": job_id, "resume_ids": [resume_id]}).status_code == 404


def test_text_docx_and_pdf_uploads(client, tmp_path):
    from reportlab.pdfgen import canvas

    assert client.post("/resumes/upload", headers=HEADERS,
                       files={"file": ("../../resume.TXT", b"Name: Jane Doe\nSkills: Python")}).status_code == 201
    path = tmp_path / "job.docx"
    document = Document()
    document.add_paragraph("Requirements: Python")
    document.save(path)
    assert client.post("/jobs/upload", headers=HEADERS,
                       files={"file": ("job.docx", path.read_bytes())}).status_code == 201
    path = tmp_path / "resume.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(50, 750, "Name: Jane Doe")
    pdf.drawString(50, 730, "Skills: Python")
    pdf.save()
    response = client.post("/resumes/upload", headers=HEADERS,
                           files={"file": ("resume.pdf", path.read_bytes())})
    assert response.status_code == 201
    assert response.json()["data"]["resume"]["candidate"]["full_name"] == "Jane Doe"


@pytest.mark.parametrize("name,content,status", [
    ("file.exe", b"bad", 415), ("resume.pdf", b"corrupt", 422),
    ("resume.txt", b"", 422), ("resume.txt", b"\xff", 422),
])
def test_bad_uploads_return_plain_errors(client, name, content, status):
    response = client.post("/resumes/upload", headers=HEADERS, files={"file": (name, content)})
    assert response.status_code == status
    assert "detail" in response.json()


def test_upload_and_text_limits(settings):
    settings.max_upload_bytes = 32
    settings.max_text_chars = 20
    with TestClient(create_app(settings, ParsingSettings())) as client:
        assert client.post("/resumes/upload", headers=HEADERS,
                           files={"file": ("a.txt", b"x" * 33)}).status_code == 413
        assert client.post("/jobs", headers=HEADERS, json={"text": "x" * 21}).status_code == 413
        assert client.post("/jobs", headers=HEADERS, content=b"x" * 100000).status_code == 413


def test_invalid_requests_and_pagination(client):
    resume_id, job_id = create_pair(client)
    assert client.get("/resumes?limit=0", headers=HEADERS).status_code == 422
    assert client.get("/resumes?offset=1", headers=HEADERS).json() == []
    assert client.get("/jobs?limit=101", headers=HEADERS).status_code == 422
    response = client.post("/analyses/rank", headers=HEADERS,
                           json={"job_id": job_id, "resume_ids": [resume_id, resume_id]})
    assert response.status_code == 422
    response = client.post("/jobs", headers=HEADERS, json={"text": "", "secret": "sensitive value"})
    assert response.status_code == 422
    assert "sensitive value" not in response.text


def test_generic_skills_produce_a_labeled_coverage_score(client):
    resume_id, _ = create_pair(client)
    job = client.post("/jobs", headers=HEADERS, json={"text": "Skills: Python, Docker"}).json()
    response = client.post("/analyses", headers=HEADERS, json={"resume_id": resume_id, "job_id": job["id"]})
    assert response.status_code == 201
    result = response.json()["data"]
    assert result["overall_score"] == 50
    assert result["skill_score_basis"] == "unweighted_mentions"


def test_api_requires_configured_keys(tmp_path):
    with pytest.raises(ValueError):
        BackendSettings(database_path=tmp_path / "test.db", api_keys=[])
    with pytest.raises(ValueError):
        BackendSettings(database_path=tmp_path / "test.db", api_keys=["weak"])
