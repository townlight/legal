from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

import civiclegal.main as legal_main
from civiclegal.corpus_access import AccessTier, LegalRecord
from civiclegal.main import app, _dispose_workpaper_repository
from civiclegal.persistence import LegalWorkpaperRepository


client = TestClient(app)
STAFF_HEADERS = {
    "X-CivicLegal-Staff-Key": "test-only-key",
    "X-CivicLegal-Role": "staff",
}
RECORDS = [
    LegalRecord("code-1", "Noise ordinance", "code", "Quiet hours.", "Code 8.12", AccessTier.PUBLIC)
]


def test_repository_persists_memo_and_hold(tmp_path: Path) -> None:
    db_path = tmp_path / "civiclegal.db"
    db_url = f"sqlite+pysqlite:///{db_path.as_posix()}"

    repository = LegalWorkpaperRepository(db_url=db_url)
    memo = repository.create_memo(topic="noise", cited_sources=["Code 8.12"])
    hold = repository.create_litigation_hold(matter="noise", records=RECORDS)
    repository.engine.dispose()

    reloaded = LegalWorkpaperRepository(db_url=db_url)
    stored_memo = reloaded.get_memo(memo.memo_id)
    stored_hold = reloaded.get_litigation_hold(hold.hold_id)
    reloaded.engine.dispose()

    assert stored_memo is not None
    assert stored_memo.not_legal_advice is True
    assert stored_hold is not None
    assert stored_hold.hold_review_required is True
    assert stored_hold.flagged_record_ids == ("code-1",)
    db_path.unlink()


def test_legal_persistence_api_round_trip(monkeypatch, tmp_path: Path) -> None:
    db_path = tmp_path / "civiclegal-api.db"
    monkeypatch.setenv("CIVICLEGAL_WORKPAPER_DB_URL", f"sqlite+pysqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CIVICLEGAL_STAFF_API_KEY", "test-only-key")
    _dispose_workpaper_repository()

    created_memo = client.post(
        "/api/v1/civiclegal/memo",
        headers=STAFF_HEADERS,
        json={"topic": "noise", "cited_sources": ["Code 8.12"]},
    )
    memo_id = created_memo.json()["memo_id"]
    fetched_memo = client.get(f"/api/v1/civiclegal/memo/{memo_id}", headers=STAFF_HEADERS)
    created_hold = client.post(
        "/api/v1/civiclegal/litigation-hold",
        headers=STAFF_HEADERS,
        json={"matter": "noise"},
    )
    hold_id = created_hold.json()["hold_id"]
    fetched_hold = client.get(
        f"/api/v1/civiclegal/litigation-hold/{hold_id}", headers=STAFF_HEADERS
    )

    _dispose_workpaper_repository()
    monkeypatch.delenv("CIVICLEGAL_WORKPAPER_DB_URL")
    monkeypatch.delenv("CIVICLEGAL_STAFF_API_KEY")

    assert created_memo.status_code == 200
    assert memo_id
    assert fetched_memo.status_code == 200
    assert fetched_memo.json()["not_legal_advice"] is True
    assert created_hold.status_code == 200
    assert hold_id
    assert fetched_hold.status_code == 200
    assert fetched_hold.json()["hold_review_required"] is True
    db_path.unlink()


def test_get_memo_without_persistence_returns_actionable_503(monkeypatch) -> None:
    monkeypatch.delenv("CIVICLEGAL_WORKPAPER_DB_URL", raising=False)
    _dispose_workpaper_repository()

    response = client.get("/api/v1/civiclegal/memo/example")

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["message"] == "Townlight Legal workpaper persistence is not configured."
    assert "Set CIVICLEGAL_WORKPAPER_DB_URL" in detail["fix"]


def test_get_hold_missing_id_returns_actionable_404(monkeypatch, tmp_path: Path) -> None:
    db_path = tmp_path / "civiclegal-missing.db"
    monkeypatch.setenv("CIVICLEGAL_WORKPAPER_DB_URL", f"sqlite+pysqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CIVICLEGAL_STAFF_API_KEY", "test-only-key")
    _dispose_workpaper_repository()

    response = client.get("/api/v1/civiclegal/litigation-hold/missing", headers=STAFF_HEADERS)

    _dispose_workpaper_repository()
    monkeypatch.delenv("CIVICLEGAL_WORKPAPER_DB_URL")
    monkeypatch.delenv("CIVICLEGAL_STAFF_API_KEY")

    assert response.status_code == 404
    detail = response.json()["detail"]
    assert detail["message"] == "Litigation-hold preflight record not found."
    assert "POST /api/v1/civiclegal/litigation-hold" in detail["fix"]
    db_path.unlink()


def test_empty_workpaper_db_url_is_treated_as_unset(monkeypatch) -> None:
    monkeypatch.setenv("CIVICLEGAL_WORKPAPER_DB_URL", "")
    monkeypatch.setenv("CIVICLEGAL_STAFF_API_KEY", "test-only-key")
    _dispose_workpaper_repository()

    stateless = client.post(
        "/api/v1/civiclegal/memo",
        json={"topic": "noise", "cited_sources": ["Code 8.12"]},
    )
    memo_get = client.get("/api/v1/civiclegal/memo/example")
    hold_get = client.get("/api/v1/civiclegal/litigation-hold/example")

    _dispose_workpaper_repository()
    monkeypatch.delenv("CIVICLEGAL_WORKPAPER_DB_URL")
    monkeypatch.delenv("CIVICLEGAL_STAFF_API_KEY")

    assert stateless.status_code == 200
    assert stateless.json()["memo_id"] is None
    for response in (memo_get, hold_get):
        assert response.status_code == 503
        detail = response.json()["detail"]
        assert detail["message"] == "Townlight Legal workpaper persistence is not configured."
        assert "Set CIVICLEGAL_WORKPAPER_DB_URL" in detail["fix"]


def test_bad_workpaper_db_url_returns_actionable_503(monkeypatch) -> None:
    monkeypatch.setenv("CIVICLEGAL_WORKPAPER_DB_URL", "not-a-valid-database-url")
    monkeypatch.setenv("CIVICLEGAL_STAFF_API_KEY", "test-only-key")
    _dispose_workpaper_repository()

    try:
        post_response = client.post(
            "/api/v1/civiclegal/memo",
            headers=STAFF_HEADERS,
            json={"topic": "noise", "cited_sources": ["Code 8.12"]},
        )
        get_response = client.get(
            "/api/v1/civiclegal/litigation-hold/example",
            headers=STAFF_HEADERS,
        )
    finally:
        _dispose_workpaper_repository()
        monkeypatch.delenv("CIVICLEGAL_WORKPAPER_DB_URL")
        monkeypatch.delenv("CIVICLEGAL_STAFF_API_KEY")

    for response in (post_response, get_response):
        assert response.status_code == 503
        detail = response.json()["detail"]
        assert detail["message"] == "Townlight Legal workpaper persistence is unavailable."
        assert "CIVICLEGAL_WORKPAPER_DB_URL" in detail["fix"]


def test_repository_rejects_empty_db_url() -> None:
    for empty in ("", "   "):
        with pytest.raises(ValueError, match="must not be empty"):
            LegalWorkpaperRepository(db_url=empty)


def test_repository_engine_hides_parameters(tmp_path: Path) -> None:
    db_path = tmp_path / "civiclegal-hide.db"
    repository = LegalWorkpaperRepository(db_url=f"sqlite+pysqlite:///{db_path.as_posix()}")
    try:
        assert repository.engine.hide_parameters is True
    finally:
        repository.engine.dispose()
        if db_path.exists():
            db_path.unlink()


def test_repository_constructor_import_error_returns_503(monkeypatch) -> None:
    monkeypatch.setenv("CIVICLEGAL_WORKPAPER_DB_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("CIVICLEGAL_STAFF_API_KEY", "test-only-key")
    _dispose_workpaper_repository()

    def _raise_import_error(*args, **kwargs):
        raise ImportError("database driver is unavailable")

    monkeypatch.setattr(legal_main, "LegalWorkpaperRepository", _raise_import_error)
    try:
        response = client.post(
            "/api/v1/civiclegal/memo",
            headers=STAFF_HEADERS,
            json={"topic": "noise", "cited_sources": ["Code 8.12"]},
        )
    finally:
        _dispose_workpaper_repository()
        monkeypatch.delenv("CIVICLEGAL_WORKPAPER_DB_URL")
        monkeypatch.delenv("CIVICLEGAL_STAFF_API_KEY")

    assert response.status_code == 503, response.text
    detail = response.json()["detail"]
    assert detail["message"] == "Townlight Legal workpaper persistence is unavailable."
    assert "CIVICLEGAL_WORKPAPER_DB_URL" in detail["fix"]


def test_bad_workpaper_db_url_port_returns_actionable_503(monkeypatch) -> None:
    monkeypatch.setenv("CIVICLEGAL_WORKPAPER_DB_URL", "postgresql://u:p@localhost:abc/db")
    monkeypatch.setenv("CIVICLEGAL_STAFF_API_KEY", "test-only-key")
    _dispose_workpaper_repository()

    try:
        post_response = client.post(
            "/api/v1/civiclegal/memo",
            headers=STAFF_HEADERS,
            json={"topic": "noise", "cited_sources": ["Code 8.12"]},
        )
        get_response = client.get(
            "/api/v1/civiclegal/litigation-hold/example",
            headers=STAFF_HEADERS,
        )
    finally:
        _dispose_workpaper_repository()
        monkeypatch.delenv("CIVICLEGAL_WORKPAPER_DB_URL")
        monkeypatch.delenv("CIVICLEGAL_STAFF_API_KEY")

    for response in (post_response, get_response):
        assert response.status_code == 503, response.text
        detail = response.json()["detail"]
        assert detail["message"] == "Townlight Legal workpaper persistence is unavailable."
        assert "CIVICLEGAL_WORKPAPER_DB_URL" in detail["fix"]


class _FailingRepository:
    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def create_memo(self, **kwargs):
        raise self._exc

    def get_memo(self, memo_id: str):
        raise self._exc

    def create_litigation_hold(self, **kwargs):
        raise self._exc

    def get_litigation_hold(self, hold_id: str):
        raise self._exc


@pytest.mark.parametrize(
    "exc",
    [
        SQLAlchemyError("boom"),
        OSError("boom"),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"),
    ],
)
def test_all_persisted_routes_return_503_when_repository_raises(
    monkeypatch, exc: Exception
) -> None:
    monkeypatch.setenv("CIVICLEGAL_WORKPAPER_DB_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("CIVICLEGAL_STAFF_API_KEY", "test-only-key")
    _dispose_workpaper_repository()
    monkeypatch.setattr(legal_main, "_get_workpaper_repository", lambda: _FailingRepository(exc))

    try:
        responses = (
            client.post(
                "/api/v1/civiclegal/memo",
                headers=STAFF_HEADERS,
                json={"topic": "noise", "cited_sources": ["Code 8.12"]},
            ),
            client.get("/api/v1/civiclegal/memo/example", headers=STAFF_HEADERS),
            client.post(
                "/api/v1/civiclegal/litigation-hold",
                headers=STAFF_HEADERS,
                json={"matter": "noise"},
            ),
            client.get("/api/v1/civiclegal/litigation-hold/example", headers=STAFF_HEADERS),
        )
    finally:
        _dispose_workpaper_repository()
        monkeypatch.delenv("CIVICLEGAL_WORKPAPER_DB_URL")
        monkeypatch.delenv("CIVICLEGAL_STAFF_API_KEY")

    for response in responses:
        assert response.status_code == 503, response.text
        detail = response.json()["detail"]
        assert detail["message"] == "Townlight Legal workpaper persistence is unavailable."
        assert "CIVICLEGAL_WORKPAPER_DB_URL" in detail["fix"]


def test_nul_id_returns_422_with_database_configured(monkeypatch, tmp_path: Path) -> None:
    db_path = tmp_path / "civiclegal-nul-id.db"
    monkeypatch.setenv("CIVICLEGAL_WORKPAPER_DB_URL", f"sqlite+pysqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CIVICLEGAL_STAFF_API_KEY", "test-only-key")
    _dispose_workpaper_repository()

    try:
        for path in (
            "/api/v1/civiclegal/memo/abc%00def",
            "/api/v1/civiclegal/litigation-hold/abc%00def",
        ):
            response = client.get(path, headers=STAFF_HEADERS)
            assert response.status_code == 422, (path, response.status_code, response.text)
            assert "NUL" in response.json()["detail"]["message"], (path, response.text)
    finally:
        _dispose_workpaper_repository()
        monkeypatch.delenv("CIVICLEGAL_WORKPAPER_DB_URL")
        monkeypatch.delenv("CIVICLEGAL_STAFF_API_KEY")
        if db_path.exists():
            db_path.unlink()
