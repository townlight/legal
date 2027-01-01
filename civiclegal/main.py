"""FastAPI runtime foundation for Townlight Legal."""
import math
import os
from typing import Annotated, Any

from townlight_core import __version__ as CIVICCORE_VERSION
from townlight_core.auth import AuthenticatedPrincipal, staff_key_gate
from sqlalchemy.exc import SQLAlchemyError
from fastapi import Depends, FastAPI, Header, HTTPException, Path, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import AfterValidator, BaseModel, Field

from civiclegal import __version__
from civiclegal.agent_ready import mount_legal_agent_ready
from civiclegal.corpus_access import (
    ROLE_TIERS,
    AccessTier,
    LegalRecord,
    filter_accessible_records,
)
from civiclegal.litigation_hold import flag_litigation_hold_candidates
from civiclegal.memo import draft_legal_memo
from civiclegal.ordinance import compare_ordinance_draft
from civiclegal.persistence import LegalWorkpaperRepository, StoredLegalMemo, StoredLitigationHold
from civiclegal.precedent import lookup_precedent
from civiclegal.public_ui import render_public_lookup_page
from civiclegal.search import search_legal_corpus
from civiclegal.statutes import track_authority_citations

app = FastAPI(
    title='Townlight Legal',
    version=__version__,
    description='Internal legal-corpus lookup, privilege-aware search, and attorney-reviewed drafting support for Townlight.',
)

_workpaper_repository: LegalWorkpaperRepository | None = None
_workpaper_db_url: str | None = None
_require_staff_key = staff_key_gate("CIVICLEGAL_STAFF_API_KEY", "X-CivicLegal-Staff-Key")


def _require_workpaper_staff(
    role: str | None = Header(default=None, alias="X-CivicLegal-Role"),
    staff_key: str | None = Header(default=None, alias="X-CivicLegal-Staff-Key"),
) -> AuthenticatedPrincipal | None:
    if _workpaper_database_url() is None:
        return None
    return _require_staff_key(role=role, staff_key=staff_key)

SAMPLE_RECORDS = [
    LegalRecord("code-1", "Noise ordinance", "code", "Quiet hours and variance standards.", "Code 8.12", AccessTier.PUBLIC),
    LegalRecord("min-1", "Prior council discussion", "minutes", "Council discussed downtown noise in 2024.", "Minutes 2024-06-11", AccessTier.STAFF),
    LegalRecord("memo-1", "Attorney memo", "legal_opinion", "Privileged work product on litigation strategy.", "Attorney Memo 2025-02", AccessTier.PRIVILEGED),
]


def _sanitize_for_json(value: Any) -> Any:
    if isinstance(value, str):
        return value.encode("utf-8", errors="replace").decode("utf-8")
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, list):
        return [_sanitize_for_json(item) for item in value]
    if isinstance(value, dict):
        return {
            _sanitize_for_json(key) if isinstance(key, (str, bytes)) else key: _sanitize_for_json(item)
            for key, item in value.items()
        }
    return value


@app.exception_handler(RequestValidationError)
async def _validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = exc.errors()
    try:
        detail = _sanitize_for_json(
            jsonable_encoder(errors, custom_encoder={bytes: lambda b: b.decode("utf-8", "replace")})
        )
    except RecursionError:
        trimmed = [
            {key: value for key, value in error.items() if key != "input"}
            for error in errors
        ]
        detail = _sanitize_for_json(
            jsonable_encoder(trimmed, custom_encoder={bytes: lambda b: b.decode("utf-8", "replace")})
        )
    return JSONResponse(status_code=422, content={"detail": detail})


def _require_utf8(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Text must not contain NUL characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("Text must be valid UTF-8.") from exc
    return value


Utf8Text = Annotated[str, AfterValidator(_require_utf8)]
ALLOWED_ROLES = tuple(ROLE_TIERS)
_ROLE_DESCRIPTION = (
    "Caller-supplied legal role (not independently authenticated): one of "
    + ", ".join(ALLOWED_ROLES)
    + ". Send one of the listed names; the server also accepts case-insensitive "
    "or hyphenated variants."
)


def _invalid_role_422() -> HTTPException:
    return HTTPException(
        status_code=422,
        detail={
            "message": "Unknown legal role.",
            "allowed_roles": list(ALLOWED_ROLES),
            "fix": "Use one of: " + ", ".join(ALLOWED_ROLES) + ".",
        },
    )


def _require_valid_id(value: str, *, label: str, fix: str) -> None:
    try:
        _require_utf8(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": f"{label} is invalid: {exc}", "fix": fix},
        ) from exc


class SearchRequest(BaseModel):
    query: Utf8Text
    role: Utf8Text = Field(
        default="staff",
        description=_ROLE_DESCRIPTION,
        json_schema_extra={"enum": list(ALLOWED_ROLES)},
    )


class PrecedentRequest(BaseModel):
    question: Utf8Text
    role: Utf8Text = Field(
        default="staff",
        description=_ROLE_DESCRIPTION,
        json_schema_extra={"enum": list(ALLOWED_ROLES)},
    )


class MemoRequest(BaseModel):
    topic: Utf8Text
    cited_sources: list[Utf8Text]


class OrdinanceRequest(BaseModel):
    proposed_title: Utf8Text
    prior_citations: list[Utf8Text]


class HoldRequest(BaseModel):
    matter: Utf8Text


class CitationRequest(BaseModel):
    topic: Utf8Text
    citations: list[Utf8Text]


@app.get("/")
def root() -> dict[str, str]:
    return {
        "name": "CivicLegal",
        "version": __version__,
        "status": "internal legal-corpus foundation",
        "message": (
            "Townlight Legal package, API foundation, privilege-aware record filtering, citation-first "
            "search, precedent lookup, memo draft scaffolds, ordinance comparison, litigation-hold "
            "candidate flags, optional database-backed memo/hold workpapers, citation tracking, and "
            "public UI foundation are online; legal advice, "
            "Westlaw/Lexis replacement, autonomous legal conclusions, live LLM calls, court filing, "
            "and external legal-system connector runtime are not implemented yet."
        ),
        "next_step": "Post-v0.1.2 roadmap: attorney-managed corpus imports, legal review queues, and cross-module handoffs",
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "civiclegal",
        "version": __version__,
        "civiccore_version": CIVICCORE_VERSION,
    }


@app.get("/civiclegal", response_class=HTMLResponse)
def public_civiclegal_page() -> str:
    return render_public_lookup_page()


@app.post("/api/v1/civiclegal/search")
def search(request: SearchRequest) -> dict[str, object]:
    try:
        hits = search_legal_corpus(request.query, SAMPLE_RECORDS, request.role)
    except ValueError as exc:
        raise _invalid_role_422() from exc
    return {"hits": [hit.__dict__ for hit in hits]}


@app.post("/api/v1/civiclegal/precedent")
def precedent(request: PrecedentRequest) -> dict[str, object]:
    try:
        result = lookup_precedent(request.question, SAMPLE_RECORDS, request.role)
    except ValueError as exc:
        raise _invalid_role_422() from exc
    return result.__dict__


@app.post("/api/v1/civiclegal/memo")
def memo(
    request: MemoRequest,
    _staff: AuthenticatedPrincipal | None = Depends(_require_workpaper_staff),
) -> dict[str, object]:
    if _workpaper_database_url() is not None:
        try:
            stored = _get_workpaper_repository().create_memo(
                topic=request.topic,
                cited_sources=request.cited_sources,
            )
        except (SQLAlchemyError, OSError, UnicodeDecodeError) as exc:
            raise _workpaper_unavailable_503() from exc
        return _stored_memo_response(stored)
    payload = draft_legal_memo(request.topic, request.cited_sources).__dict__
    payload["memo_id"] = None
    return payload


@app.get("/api/v1/civiclegal/memo/{memo_id}")
def get_memo(
    memo_id: str,
    _staff: AuthenticatedPrincipal | None = Depends(_require_workpaper_staff),
) -> dict[str, object]:
    if _workpaper_database_url() is None:
        raise HTTPException(status_code=503, detail={"message":"Townlight Legal workpaper persistence is not configured.","fix":"Set CIVICLEGAL_WORKPAPER_DB_URL to retrieve persisted attorney-review memo drafts."})
    _require_valid_id(
        memo_id,
        label="memo_id",
        fix="Use a memo_id returned by POST /api/v1/civiclegal/memo.",
    )
    try:
        stored = _get_workpaper_repository().get_memo(memo_id)
    except (SQLAlchemyError, OSError, UnicodeDecodeError) as exc:
        raise _workpaper_unavailable_503() from exc
    if stored is None:
        raise HTTPException(status_code=404, detail={"message":"Legal memo draft record not found.","fix":"Use a memo_id returned by POST /api/v1/civiclegal/memo."})
    return _stored_memo_response(stored)


@app.post("/api/v1/civiclegal/ordinance-comparison")
def ordinance_comparison(request: OrdinanceRequest) -> dict[str, object]:
    return compare_ordinance_draft(request.proposed_title, request.prior_citations).__dict__


@app.post("/api/v1/civiclegal/litigation-hold")
def litigation_hold(
    request: HoldRequest,
    _staff: AuthenticatedPrincipal | None = Depends(_require_workpaper_staff),
) -> dict[str, object]:
    if _workpaper_database_url() is not None:
        try:
            stored = _get_workpaper_repository().create_litigation_hold(
                matter=request.matter,
                records=SAMPLE_RECORDS,
            )
        except (SQLAlchemyError, OSError, UnicodeDecodeError) as exc:
            raise _workpaper_unavailable_503() from exc
        return _stored_hold_response(stored)
    payload = flag_litigation_hold_candidates(request.matter, SAMPLE_RECORDS).__dict__
    payload["hold_id"] = None
    return payload


@app.get("/api/v1/civiclegal/litigation-hold/{hold_id}")
def get_litigation_hold(
    hold_id: str,
    _staff: AuthenticatedPrincipal | None = Depends(_require_workpaper_staff),
) -> dict[str, object]:
    if _workpaper_database_url() is None:
        raise HTTPException(status_code=503, detail={"message":"Townlight Legal workpaper persistence is not configured.","fix":"Set CIVICLEGAL_WORKPAPER_DB_URL to retrieve persisted litigation-hold preflight records."})
    _require_valid_id(
        hold_id,
        label="hold_id",
        fix="Use a hold_id returned by POST /api/v1/civiclegal/litigation-hold.",
    )
    try:
        stored = _get_workpaper_repository().get_litigation_hold(hold_id)
    except (SQLAlchemyError, OSError, UnicodeDecodeError) as exc:
        raise _workpaper_unavailable_503() from exc
    if stored is None:
        raise HTTPException(status_code=404, detail={"message":"Litigation-hold preflight record not found.","fix":"Use a hold_id returned by POST /api/v1/civiclegal/litigation-hold."})
    return _stored_hold_response(stored)


@app.post("/api/v1/civiclegal/citation-tracker")
def citation_tracker(request: CitationRequest) -> dict[str, object]:
    return track_authority_citations(request.topic, request.citations).__dict__


@app.get("/api/v1/civiclegal/accessible-records/{role}")
def accessible_records(
    role: Annotated[
        str,
        Path(
            description=_ROLE_DESCRIPTION,
            json_schema_extra={"enum": list(ALLOWED_ROLES)},
        ),
    ],
) -> dict[str, object]:
    # The role is caller-supplied and not independently authenticated in this foundation;
    # do not load real privileged records until a real role check is added.
    try:
        records = filter_accessible_records(SAMPLE_RECORDS, role)
    except ValueError as exc:
        raise _invalid_role_422() from exc
    return {"records": [record.__dict__ for record in records]}

@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    """Return an empty favicon response so browser QA has a clean console."""

    return Response(status_code=204)


def _workpaper_database_url() -> str | None:
    return os.environ.get("CIVICLEGAL_WORKPAPER_DB_URL", "").strip() or None


def _workpaper_unavailable_503() -> HTTPException:
    return HTTPException(
        status_code=503,
        detail={
            "message": "Townlight Legal workpaper persistence is unavailable.",
            "fix": "Check CIVICLEGAL_WORKPAPER_DB_URL and database connectivity, then retry.",
        },
    )


def _get_workpaper_repository() -> LegalWorkpaperRepository:
    global _workpaper_db_url, _workpaper_repository
    db_url = _workpaper_database_url()
    if db_url is None:
        raise RuntimeError("CIVICLEGAL_WORKPAPER_DB_URL is not configured.")
    if _workpaper_repository is None or db_url != _workpaper_db_url:
        _dispose_workpaper_repository()
        try:
            repository = LegalWorkpaperRepository(db_url=db_url)
        except (SQLAlchemyError, ImportError, ValueError, OSError) as exc:
            raise _workpaper_unavailable_503() from exc
        _workpaper_repository = repository
        _workpaper_db_url = db_url
    return _workpaper_repository


def _dispose_workpaper_repository() -> None:
    global _workpaper_repository
    if _workpaper_repository is not None:
        _workpaper_repository.engine.dispose()
        _workpaper_repository = None


def _stored_memo_response(stored: StoredLegalMemo) -> dict[str, object]:
    return {
        "memo_id": stored.memo_id,
        "topic": stored.topic,
        "sections": list(stored.sections),
        "attorney_review_required": stored.attorney_review_required,
        "not_legal_advice": stored.not_legal_advice,
        "created_at": stored.created_at.isoformat(),
    }


def _stored_hold_response(stored: StoredLitigationHold) -> dict[str, object]:
    return {
        "hold_id": stored.hold_id,
        "matter": stored.matter,
        "flagged_record_ids": list(stored.flagged_record_ids),
        "hold_review_required": stored.hold_review_required,
        "created_at": stored.created_at.isoformat(),
    }


mount_legal_agent_ready(app)
