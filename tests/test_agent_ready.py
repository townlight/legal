"""Agent-Ready Standard v1.0 regression tests for Townlight Legal."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib import robotparser

import pytest
import sqlalchemy as sa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from townlight_core import __version__ as CORE_VERSION
from townlight_core.agent_ready import load_policy_from_env

from civiclegal import __version__
from civiclegal.agent_ready import (
    _DENIED_PREFIXES,
    ENV_PREFIX,
    PUBLIC_ROUTES,
    mount_legal_agent_ready,
    require_agent_operator,
    resolve_agent_access_path,
)
from civiclegal.main import _dispose_workpaper_repository, app
from civiclegal.persistence import LegalWorkpaperRepository, legal_memo_records, litigation_hold_records

REPO_ROOT = Path(__file__).resolve().parents[1]
STAFF_HEADERS = {
    "X-CivicLegal-Staff-Key": "test-only-key",
    "X-CivicLegal-Role": "staff",
}
PUBLIC_POST_ROUTES = {
    "/api/v1/civiclegal/search": {"query": "noise", "role": "staff"},
    "/api/v1/civiclegal/precedent": {"question": "noise", "role": "staff"},
    "/api/v1/civiclegal/ordinance-comparison": {
        "proposed_title": "Noise",
        "prior_citations": ["Ord. 1"],
    },
    "/api/v1/civiclegal/citation-tracker": {"topic": "noise", "citations": ["Case 1"]},
}
MEMO_PAYLOAD = {"topic": "noise", "cited_sources": ["Code 8.12"]}
HOLD_PAYLOAD = {"matter": "noise"}
PUBLIC_GET_ROUTES = (
    "/health",
    "/",
    "/civiclegal",
    "/api/v1/civiclegal/accessible-records/{role}",
)


@pytest.fixture(autouse=True)
def _configured_operator_auth(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("CIVICLEGAL_STAFF_API_KEY", "test-only-key")
    monkeypatch.delenv("CIVICLEGAL_WORKPAPER_DB_URL", raising=False)
    yield


@pytest.fixture(autouse=True)
def _reset_agent_policy() -> Any:
    store = app.state.agent_access_store
    store.update_policy(
        public_agents_enabled=True,
        ai_training_allowed=False,
        delegated_agents_enabled=False,
        rate_limit_per_minute=60,
    )
    yield
    store.update_policy(
        public_agents_enabled=True,
        ai_training_allowed=False,
        delegated_agents_enabled=False,
        rate_limit_per_minute=60,
    )


def _client(ip: str = "198.51.100.20") -> TestClient:
    return TestClient(app, client=(ip, 50000))


def _operator_client() -> TestClient:
    return TestClient(app, client=("127.0.0.1", 50000))


class _UvicornRootPath:
    """Simulate uvicorn setting scope['path'] = root_path + request path."""

    def __init__(self, app: Any, root_path: str) -> None:
        self.app = app
        self.root_path = root_path

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            scope = dict(scope)
            scope["root_path"] = self.root_path
            scope["path"] = self.root_path + scope["path"]
        await self.app(scope, receive, send)


def test_discovery_endpoints_and_public_openapi() -> None:
    client = _client("198.51.100.21")
    health = client.get("/health")
    assert health.status_code == 200
    payload = health.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "civiclegal"
    assert payload["version"] == __version__
    assert payload["civiccore_version"] == CORE_VERSION

    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    robots_text = robots.text
    assert "# ForkCommons Agent-Ready Standard v1.0" in robots_text
    assert "Content-Signal: search=yes, ai-input=yes, ai-train=no" in robots_text
    assert robots_text.index("Allow:") < robots_text.index("Disallow:")
    for route in PUBLIC_POST_ROUTES:
        assert f"Allow: {route}" in robots_text, route

    parser = robotparser.RobotFileParser()
    parser.parse(robots_text.splitlines())
    assert parser.can_fetch("*", "/health")
    assert parser.can_fetch("*", "/llms.txt")
    assert parser.can_fetch("*", "/civiclegal")
    assert parser.can_fetch("*", "/api/v1/public/openapi.json")
    for route in PUBLIC_POST_ROUTES:
        assert parser.can_fetch("*", route), route
    assert parser.can_fetch("*", "/api/v1/civiclegal/accessible-records/staff")
    assert not parser.can_fetch("*", "/api/v1/civiclegal/memo")
    assert not parser.can_fetch("*", "/api/v1/civiclegal/memo/example")
    assert not parser.can_fetch("*", "/api/v1/civiclegal/litigation-hold")
    assert not parser.can_fetch("*", "/api/v1/civiclegal/litigation-hold/example")
    assert not parser.can_fetch("*", "/api/v1/agent/mcp")
    assert not parser.can_fetch("*", "/openapi.json")
    assert not parser.can_fetch("*", "/docs")
    assert not parser.can_fetch("*", "/redoc")

    llms = client.get("/llms.txt")
    assert llms.status_code == 200
    assert "Townlight Legal" in llms.text
    assert __version__ in llms.text
    for route in PUBLIC_ROUTES:
        assert route in llms.text
    for route in PUBLIC_POST_ROUTES:
        assert f"- POST `{route}`\n" in llms.text, route
        assert f"- `{route}`\n" not in llms.text, route
    assert "operator controls are API-only on unreleased `main`, dedicated UI/CLI pending" in llms.text
    assert "Policy changes and token administration" in llms.text
    assert "Municipal publication windows" not in llms.text
    assert "host module supplies operator UI controls" not in llms.text
    assert "## Operator Control Surface Status" in llms.text
    assert "Turning public agent access off also returns 403" in llms.text
    assert "Persisted legal workpaper routes" in llms.text
    assert "API docs (`/openapi.json`, `/docs`, `/redoc`, `/favicon.ico`, `/docs/oauth2-redirect`) are blocked for agent Bearer tokens." in llms.text
    assert "agent tokens are blocked on all four" in llms.text
    assert "CIVICLEGAL_STAFF_API_KEY" in llms.text
    assert "- `/api/v1/civiclegal/memo`\n" not in llms.text
    assert "- `/api/v1/civiclegal/litigation-hold`\n" not in llms.text

    public_openapi = client.get("/api/v1/public/openapi.json")
    assert public_openapi.status_code == 200
    schema = public_openapi.json()
    assert set(schema["paths"]) == set(PUBLIC_GET_ROUTES)
    assert "securitySchemes" not in schema.get("components", {})
    for item in schema["paths"].values():
        for operation in item.values():
            assert "security" not in operation
    for denied in (
        "/api/v1/civiclegal/memo",
        "/api/v1/civiclegal/litigation-hold",
    ):
        assert denied in _DENIED_PREFIXES, denied
    for private_path in (
        "/api/v1/civiclegal/memo",
        "/api/v1/civiclegal/memo/{memo_id}",
        "/api/v1/civiclegal/litigation-hold",
        "/api/v1/civiclegal/litigation-hold/{hold_id}",
        "/api/v1/agent/policy",
        "/api/v1/agent/tokens",
        "/api/v1/agent/audit",
        "/api/v1/agent/mcp",
    ):
        assert private_path not in schema["paths"], private_path
    for post_only_public in PUBLIC_POST_ROUTES:
        assert post_only_public not in schema["paths"], post_only_public

    full_paths = app.openapi()["paths"]
    for route in PUBLIC_ROUTES:
        assert route in full_paths, f"runtime app missing public route {route}"

    static_llms = (REPO_ROOT / "docs" / "llms.txt").read_text(encoding="utf-8")
    assert llms.text.splitlines() == static_llms.splitlines()
    static_api = (REPO_ROOT / "docs" / "AGENT-API.md").read_text(encoding="utf-8")
    for route in PUBLIC_ROUTES:
        assert route in static_llms
        assert route in static_api
    for route in PUBLIC_POST_ROUTES:
        assert f"- POST `{route}`\n" in static_llms, route
        assert f"- `{route}`\n" not in static_llms, route
    assert "Municipal publication windows" not in static_llms
    assert "Policy changes and token administration" in static_llms
    assert "## Operator Control Surface Status" in static_llms
    assert "civiccore_version" in static_api
    assert "1.3.0.dev6" in static_api
    assert "CIVICLEGAL_STAFF_API_KEY" in static_api
    assert "civiclegal.json" in static_api

    manifest = json.loads((REPO_ROOT / "install-manifest.json").read_text(encoding="utf-8"))
    assert manifest["product"] == "Townlight Legal"
    assert manifest["version"] == "0.1.2"
    assert manifest["agent_readiness_level"] == 0
    assert manifest["unreleased_main_level"] == 3
    assert manifest["public_endpoints"]["api_base"] == "/api/v1/public"
    platform = manifest["platforms"][0]
    assert platform["install_kind"] == "source"
    assert "not in the signed Windows 1.13.0.3 MSI" in platform["signature_note"]
    assert "API docs (/openapi.json, /docs, /redoc, /favicon.ico, /docs/oauth2-redirect); agent tokens blocked" in manifest[
        "human_only_gates"
    ]
    assert any("X-CivicLegal-Staff-Key" in gate for gate in manifest["human_only_gates"])


def test_public_agents_off_switch_and_persisted_routes_still_work() -> None:
    public_client = _client("198.51.100.22")
    operator_client = _operator_client()
    assert public_client.get("/").status_code == 200
    assert public_client.get("/civiclegal").status_code == 200
    assert public_client.get("/health").status_code == 200
    assert public_client.get("/robots.txt").status_code == 200
    assert public_client.get("/favicon.ico").status_code == 204

    policy = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": False},
    )
    assert policy.status_code == 200, policy.text
    assert policy.json()["public_agents_enabled"] is False

    robots = public_client.get("/robots.txt")
    assert robots.status_code == 200
    assert "Content-Signal: search=no, ai-input=no, ai-train=no" in robots.text
    assert "Disallow: /" in robots.text

    for path in (
        "/llms.txt",
        "/api/v1/public/openapi.json",
        "/",
        "/civiclegal",
        "/api/v1/civiclegal/accessible-records/staff",
    ):
        response = public_client.get(path)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "public_agents_disabled"

    for path, payload in PUBLIC_POST_ROUTES.items():
        response = public_client.post(path, json=payload)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "public_agents_disabled"

    assert public_client.get("/health").status_code == 200
    assert public_client.get("/robots.txt").status_code == 200
    assert public_client.get("/favicon.ico").status_code == 204

    # Persisted legal workpaper routes remain reachable when public agents are off.
    form = public_client.post("/api/v1/civiclegal/memo", json=MEMO_PAYLOAD)
    assert form.status_code == 200, form.text
    assert form.json()["memo_id"] is None
    prep = public_client.post("/api/v1/civiclegal/litigation-hold", json=HOLD_PAYLOAD)
    assert prep.status_code == 200, prep.text
    assert prep.json()["hold_id"] is None
    assert public_client.get("/api/v1/civiclegal/memo/example").status_code == 503
    assert public_client.get("/api/v1/civiclegal/litigation-hold/example").status_code == 503


def test_public_rate_limit_and_health_exemption() -> None:
    operator_client = _operator_client()
    policy = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"rate_limit_per_minute": 1},
    )
    assert policy.status_code == 200

    client = _client("198.51.100.23")
    first = client.get("/civiclegal")
    assert first.status_code == 200
    second = client.get("/civiclegal")
    assert second.status_code == 429
    assert int(second.headers["retry-after"]) >= 1
    assert second.json()["error"]["code"] == "public_rate_limited"
    assert client.get("/health").status_code == 200
    assert client.get("/robots.txt").status_code == 200

    # Discovery and public routes (including public compute POST routes) share one bucket.
    for path in (
        "/llms.txt",
        "/api/v1/public/openapi.json",
        "/",
        "/api/v1/civiclegal/accessible-records/staff",
    ):
        limited = client.get(path)
        assert limited.status_code == 429, path
        assert int(limited.headers["retry-after"]) >= 1
        assert limited.json()["error"]["code"] == "public_rate_limited"
    for path, payload in PUBLIC_POST_ROUTES.items():
        limited_post = client.post(path, json=payload)
        assert limited_post.status_code == 429, path
        assert int(limited_post.headers["retry-after"]) >= 1
        assert limited_post.json()["error"]["code"] == "public_rate_limited"

    # Persisted legal workpaper routes are not subject to the public bucket.
    form = client.post("/api/v1/civiclegal/memo", json=MEMO_PAYLOAD)
    assert form.status_code == 200

    # A different client address gets its own bucket.
    other = _client("198.51.100.29")
    assert other.get("/").status_code == 200
    other_limited = other.get("/")
    assert other_limited.status_code == 429
    assert other_limited.json()["error"]["code"] == "public_rate_limited"


def test_delegated_mcp_lifecycle_audit_and_revocation() -> None:
    operator_client = _operator_client()
    minted = operator_client.post(
        "/api/v1/agent/tokens",
        headers=STAFF_HEADERS,
        json={"name": "legal-test-agent", "scopes": ["read"]},
    )
    assert minted.status_code == 201, minted.text
    token = minted.json()["bearer_token"]
    token_id = minted.json()["token"]["id"]
    agent_headers = {"Authorization": f"Bearer {token}"}
    agent_client = _client("198.51.100.24")

    disabled = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert disabled.status_code == 403
    assert disabled.json()["error"]["code"] == "delegated_agents_disabled"

    enabled = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"delegated_agents_enabled": True},
    )
    assert enabled.status_code == 200

    init = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert init.status_code == 200
    assert init.json()["result"]["serverInfo"]["name"] == "Townlight Legal"

    notified = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert notified.status_code == 202

    tools = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    )
    tool_names = {tool["name"] for tool in tools.json()["result"]["tools"]}
    assert tool_names == {"legal_health"}

    call_health = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "legal_health", "arguments": {}},
        },
    )
    assert call_health.status_code == 200
    health_payload = json.loads(call_health.json()["result"]["content"][0]["text"])
    assert health_payload["status"] == "ok"
    assert health_payload["service"] == "civiclegal"
    assert health_payload["version"] == __version__
    assert health_payload["civiccore_version"] == CORE_VERSION

    for _ in range(5):
        ping = agent_client.post(
            "/api/v1/agent/mcp",
            headers=agent_headers,
            json={"jsonrpc": "2.0", "id": 5, "method": "ping"},
        )
        assert ping.status_code == 200

    audit = operator_client.get("/api/v1/agent/audit", headers=STAFF_HEADERS)
    assert audit.status_code == 200
    audit_payload = audit.json()
    assert audit_payload["ping_count"] >= 5
    entries = audit_payload["entries"]
    assert any(entry["path_or_tool"] == "mcp:tool:legal_health" for entry in entries)
    for entry in entries:
        assert {"token_id", "token_name", "method", "path_or_tool", "outcome", "status_code"} <= set(
            entry
        )

    tokens = operator_client.get("/api/v1/agent/tokens", headers=STAFF_HEADERS)
    assert tokens.status_code == 200
    assert token not in tokens.text

    revoked = operator_client.delete(
        f"/api/v1/agent/tokens/{token_id}",
        headers=STAFF_HEADERS,
    )
    assert revoked.status_code == 200
    after_revoke = agent_client.post(
        "/api/v1/agent/mcp",
        headers=agent_headers,
        json={"jsonrpc": "2.0", "id": 6, "method": "tools/list"},
    )
    assert after_revoke.status_code == 401
    assert after_revoke.json()["error"]["code"] == "agent_token_revoked"


def test_human_only_gate_blocks_agent_tokens_on_persisted_and_control_routes() -> None:
    operator_client = _operator_client()
    minted = operator_client.post(
        "/api/v1/agent/tokens",
        headers=STAFF_HEADERS,
        json={"name": "human-gate-agent", "scopes": ["read"]},
    )
    assert minted.status_code == 201
    agent_headers = {"Authorization": f"Bearer {minted.json()['bearer_token']}"}
    agent_client = _client("198.51.100.25")

    for method, path, payload in (
        ("POST", "/api/v1/civiclegal/memo", MEMO_PAYLOAD),
        ("GET", "/api/v1/civiclegal/memo/example", None),
        ("POST", "/api/v1/civiclegal/litigation-hold", HOLD_PAYLOAD),
        ("GET", "/api/v1/civiclegal/litigation-hold/example", None),
        ("GET", "/api/v1/agent/policy", None),
        ("PUT", "/api/v1/agent/policy", {}),
        ("GET", "/api/v1/agent/tokens", None),
        ("POST", "/api/v1/agent/tokens", {"name": "x", "scopes": ["read"]}),
        ("DELETE", "/api/v1/agent/tokens/tok-001", None),
        ("GET", "/api/v1/agent/audit", None),
        ("GET", "/openapi.json", None),
        ("GET", "/docs", None),
        ("GET", "/redoc", None),
        ("GET", "/favicon.ico", None),
        ("GET", "/docs/oauth2-redirect", None),
    ):
        response = agent_client.request(method, path, headers=agent_headers, json=payload)
        assert response.status_code == 403, f"{method} {path} returned {response.status_code}"
        assert response.json()["detail"] == "This operation requires a human operator session."

    # Discovery and public routes remain reachable with an agent Bearer token.
    for path in (
        "/health",
        "/robots.txt",
        "/llms.txt",
        "/api/v1/public/openapi.json",
        "/",
        "/civiclegal",
        "/api/v1/civiclegal/accessible-records/staff",
    ):
        assert agent_client.get(path, headers=agent_headers).status_code == 200, path
    for path, payload in PUBLIC_POST_ROUTES.items():
        response = agent_client.post(path, headers=agent_headers, json=payload)
        assert response.status_code == 200, f"{path} returned {response.status_code}: {response.text}"


def test_persisted_workpaper_routes_require_staff_key_with_database_configured(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_path = tmp_path / "civiclegal-agent-ready.db"
    db_url = f"sqlite+pysqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("CIVICLEGAL_WORKPAPER_DB_URL", db_url)
    _dispose_workpaper_repository()
    try:
        operator_client = _operator_client()
        minted = operator_client.post(
            "/api/v1/agent/tokens",
            headers=STAFF_HEADERS,
            json={"name": "persistence-gate-agent", "scopes": ["read"]},
        )
        assert minted.status_code == 201, minted.text
        agent_headers = {"Authorization": f"Bearer {minted.json()['bearer_token']}"}
        agent_client = _client("198.51.100.27")

        for method, path, payload in (
            ("POST", "/api/v1/civiclegal/memo", MEMO_PAYLOAD),
            ("GET", "/api/v1/civiclegal/memo/example", None),
            ("POST", "/api/v1/civiclegal/litigation-hold", HOLD_PAYLOAD),
            ("GET", "/api/v1/civiclegal/litigation-hold/example", None),
        ):
            blocked = agent_client.request(method, path, headers=agent_headers, json=payload)
            assert blocked.status_code == 403, path
            assert blocked.json()["detail"] == (
                "This operation requires a human operator session."
            )

        # Public compute POST routes stay stateless even with a database configured.
        for path, payload in PUBLIC_POST_ROUTES.items():
            public_response = agent_client.post(path, headers=agent_headers, json=payload)
            assert public_response.status_code == 200, f"{path}: {public_response.text}"
        assert not db_path.exists()

        # All four persisted routes require the staff key when the database is configured.
        persisted_routes = (
            ("POST", "/api/v1/civiclegal/memo", MEMO_PAYLOAD),
            ("GET", "/api/v1/civiclegal/memo/example", None),
            ("POST", "/api/v1/civiclegal/litigation-hold", HOLD_PAYLOAD),
            ("GET", "/api/v1/civiclegal/litigation-hold/example", None),
        )
        for method, path, payload in persisted_routes:
            missing_role = operator_client.request(
                method,
                path,
                headers={"X-CivicLegal-Staff-Key": "test-only-key"},
                json=payload,
            )
            assert missing_role.status_code == 403, path
            assert missing_role.json()["detail"]["message"] == "Staff role required."
            wrong_role = operator_client.request(
                method,
                path,
                headers={"X-CivicLegal-Staff-Key": "test-only-key", "X-CivicLegal-Role": "viewer"},
                json=payload,
            )
            assert wrong_role.status_code == 403, path
            assert wrong_role.json()["detail"]["message"] == "Staff role required."
            wrong_key = operator_client.request(
                method,
                path,
                headers={"X-CivicLegal-Staff-Key": "not-the-key", "X-CivicLegal-Role": "staff"},
                json=payload,
            )
            assert wrong_key.status_code == 403, path
            assert wrong_key.json()["detail"]["message"] == "Staff API key is missing or invalid."
        assert not db_path.exists()

        repository = LegalWorkpaperRepository(db_url=db_url)
        try:
            with repository.engine.begin() as connection:
                memo_count = connection.execute(
                    sa.select(sa.func.count()).select_from(legal_memo_records)
                ).scalar_one()
                hold_count = connection.execute(
                    sa.select(sa.func.count()).select_from(litigation_hold_records)
                ).scalar_one()
            assert memo_count == 0
            assert hold_count == 0

            # A human staff-key POST writes memo and litigation-hold rows.
            saved_memo = operator_client.post(
                "/api/v1/civiclegal/memo",
                headers=STAFF_HEADERS,
                json=MEMO_PAYLOAD,
            )
            assert saved_memo.status_code == 200, saved_memo.text
            memo_id = saved_memo.json()["memo_id"]
            assert memo_id
            fetched_memo = operator_client.get(
                f"/api/v1/civiclegal/memo/{memo_id}",
                headers=STAFF_HEADERS,
            )
            assert fetched_memo.status_code == 200
            assert fetched_memo.json()["not_legal_advice"] is True
            assert (
                operator_client.get(f"/api/v1/civiclegal/memo/{memo_id}").status_code
                == 403
            )

            saved_hold = operator_client.post(
                "/api/v1/civiclegal/litigation-hold",
                headers=STAFF_HEADERS,
                json=HOLD_PAYLOAD,
            )
            assert saved_hold.status_code == 200, saved_hold.text
            hold_id = saved_hold.json()["hold_id"]
            assert hold_id
            fetched_hold = operator_client.get(
                f"/api/v1/civiclegal/litigation-hold/{hold_id}",
                headers=STAFF_HEADERS,
            )
            assert fetched_hold.status_code == 200
            assert fetched_hold.json()["hold_review_required"] is True

            with repository.engine.begin() as connection:
                memo_count = connection.execute(
                    sa.select(sa.func.count()).select_from(legal_memo_records)
                ).scalar_one()
                hold_count = connection.execute(
                    sa.select(sa.func.count()).select_from(litigation_hold_records)
                ).scalar_one()
            assert memo_count == 1
            assert hold_count == 1

            # With public agents OFF, human staff-key POSTs to persisted routes still succeed.
            off = operator_client.put(
                "/api/v1/agent/policy",
                headers=STAFF_HEADERS,
                json={"public_agents_enabled": False},
            )
            assert off.status_code == 200
            for path, payload, id_field in (
                ("/api/v1/civiclegal/memo", MEMO_PAYLOAD, "memo_id"),
                ("/api/v1/civiclegal/litigation-hold", HOLD_PAYLOAD, "hold_id"),
            ):
                still_saved = operator_client.post(
                    path,
                    headers=STAFF_HEADERS,
                    json=payload,
                )
                assert still_saved.status_code == 200, (path, still_saved.text)
                assert still_saved.json()[id_field]

            # With the staff key unconfigured, all four persisted routes return 503.
            monkeypatch.delenv("CIVICLEGAL_STAFF_API_KEY", raising=False)
            for method, path, payload in (
                ("POST", "/api/v1/civiclegal/memo", MEMO_PAYLOAD),
                ("GET", f"/api/v1/civiclegal/memo/{memo_id}", None),
                ("POST", "/api/v1/civiclegal/litigation-hold", HOLD_PAYLOAD),
                ("GET", f"/api/v1/civiclegal/litigation-hold/{hold_id}", None),
            ):
                unconfigured = operator_client.request(
                    method,
                    path,
                    headers=STAFF_HEADERS,
                    json=payload,
                )
                assert unconfigured.status_code == 503, path
                assert "Staff API key auth is not configured." in unconfigured.text
                assert "CIVICLEGAL_STAFF_API_KEY" in unconfigured.text
        finally:
            repository.engine.dispose()
    finally:
        _dispose_workpaper_repository()


def test_operator_requires_human_staff_session_in_default_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client("198.51.100.26")
    monkeypatch.delenv("CIVICLEGAL_STAFF_API_KEY", raising=False)
    unconfigured = client.get("/api/v1/agent/policy")
    assert unconfigured.status_code == 503
    assert "Staff API key auth is not configured." in unconfigured.text
    assert "CIVICLEGAL_STAFF_API_KEY" in unconfigured.text

    monkeypatch.setenv("CIVICLEGAL_STAFF_API_KEY", "test-only-key")
    missing = client.get("/api/v1/agent/policy")
    assert missing.status_code == 403
    assert missing.json()["detail"]["message"] == "Staff role required."

    wrong_role = client.get(
        "/api/v1/agent/policy",
        headers={
            "X-CivicLegal-Staff-Key": "test-only-key",
            "X-CivicLegal-Role": "viewer",
        },
    )
    assert wrong_role.status_code == 403
    assert wrong_role.json()["detail"]["message"] == "Staff role required."

    wrong_key = client.get(
        "/api/v1/agent/policy",
        headers={
            "X-CivicLegal-Staff-Key": "not-the-key",
            "X-CivicLegal-Role": "staff",
        },
    )
    assert wrong_key.status_code == 403
    assert wrong_key.json()["detail"]["message"] == "Staff API key is missing or invalid."

    # An agent Bearer token cannot administer Agent Access.
    agent_token_headers = {"Authorization": "Bearer tl_agent_not-a-real-token"}
    agent_policy = client.get("/api/v1/agent/policy", headers=agent_token_headers)
    assert agent_policy.status_code == 403
    assert agent_policy.json()["detail"] == "This operation requires a human operator session."

    allowed = client.get("/api/v1/agent/policy", headers=STAFF_HEADERS)
    assert allowed.status_code == 200
    assert allowed.json()["public_agents_enabled"] is True

    app.dependency_overrides[require_agent_operator] = lambda: "override-operator"
    try:
        overridden = client.get("/api/v1/agent/policy")
        assert overridden.status_code == 200
    finally:
        app.dependency_overrides.pop(require_agent_operator, None)


def test_env_policy_typo_fails_closed_and_sidecar_precedence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    policy = load_policy_from_env("CIVICLEGAL")
    assert policy.public_agents_enabled is True
    assert policy.ai_training_allowed is False
    assert policy.delegated_agents_enabled is False
    assert policy.rate_limit_per_minute == 60

    monkeypatch.setenv("CIVICLEGAL_PUBLIC_AGENTS_ENABLED", "tru")
    typo_policy = load_policy_from_env("CIVICLEGAL")
    assert typo_policy.public_agents_enabled is False

    override = tmp_path / "override.json"
    profile_root = tmp_path / "profile"
    monkeypatch.setenv("CIVICLEGAL_AGENT_ACCESS_PATH", str(override))
    monkeypatch.setenv("TOWNLIGHT_PROFILE_ROOT", str(profile_root))
    # When both are set, the explicit agent-access override wins.
    assert resolve_agent_access_path() == override

    monkeypatch.delenv("CIVICLEGAL_AGENT_ACCESS_PATH")
    assert (
        resolve_agent_access_path()
        == profile_root / "agent-access" / "civiclegal.json"
    )

    monkeypatch.delenv("TOWNLIGHT_PROFILE_ROOT")
    monkeypatch.setenv("CIVICLEGAL_TESTING", "1")
    testing_path = resolve_agent_access_path()
    assert testing_path.parent.name == "townlight-agent-access"
    assert testing_path.name.startswith("civiclegal-")

    monkeypatch.delenv("CIVICLEGAL_TESTING")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    if os.name == "nt":
        assert resolve_agent_access_path().name == "civiclegal.json"


def test_mount_uses_civiclegal_env_prefix_for_default_policy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert ENV_PREFIX == "CIVICLEGAL"
    monkeypatch.setenv(
        "CIVICLEGAL_AGENT_ACCESS_PATH", str(tmp_path / "agent-access.json")
    )
    monkeypatch.setenv("CIVICLEGAL_PUBLIC_AGENTS_ENABLED", "false")
    monkeypatch.setenv("CIVICLEGAL_AI_TRAINING_ALLOWED", "true")
    monkeypatch.setenv("CIVICLEGAL_DELEGATED_AGENTS_ENABLED", "true")
    monkeypatch.setenv("CIVICLEGAL_AGENT_RATE_LIMIT_PER_MINUTE", "17")

    fresh_app = FastAPI()
    store = mount_legal_agent_ready(fresh_app)
    policy = store.policy()
    assert policy.public_agents_enabled is False
    assert policy.ai_training_allowed is True
    assert policy.delegated_agents_enabled is True
    assert policy.rate_limit_per_minute == 17

    # A different prefix must not pick up CIVICLEGAL_* values.
    other = load_policy_from_env("OTHER_MODULE")
    assert other.public_agents_enabled is True
    assert other.ai_training_allowed is False
    assert other.delegated_agents_enabled is False
    assert other.rate_limit_per_minute == 60


def test_root_path_prefix_enforces_public_policy_and_mcp() -> None:
    operator_client = _operator_client()
    minted = operator_client.post(
        "/api/v1/agent/tokens",
        headers=STAFF_HEADERS,
        json={"name": "root-path-agent", "scopes": ["read"]},
    )
    assert minted.status_code == 201, minted.text
    token = minted.json()["bearer_token"]
    enabled = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"delegated_agents_enabled": True, "public_agents_enabled": False},
    )
    assert enabled.status_code == 200

    prefixed = TestClient(app, client=("198.51.100.30", 50000), root_path="/legal")
    off_page = prefixed.get("/legal/civiclegal")
    assert off_page.status_code == 403
    assert off_page.json()["error"]["code"] == "public_agents_disabled"

    mcp = prefixed.post(
        "/legal/api/v1/agent/mcp",
        headers={"Authorization": f"Bearer {token}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert mcp.status_code == 200, mcp.text
    assert {tool["name"] for tool in mcp.json()["result"]["tools"]} == {"legal_health"}


def test_trusted_proxy_isolates_resident_public_rate_limit_buckets() -> None:
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    operator_client = _operator_client()
    policy = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"rate_limit_per_minute": 1},
    )
    assert policy.status_code == 200

    proxied = ProxyHeadersMiddleware(app, trusted_hosts=["172.30.0.1"])
    gateway_client = TestClient(proxied, client=("172.30.0.1", 50000))
    resident_a = gateway_client.get(
        "/civiclegal",
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    assert resident_a.status_code == 200
    resident_b = gateway_client.get(
        "/civiclegal",
        headers={"X-Forwarded-For": "203.0.113.11"},
    )
    assert resident_b.status_code == 200
    resident_a_again = gateway_client.get(
        "/civiclegal",
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    assert resident_a_again.status_code == 429
    assert resident_a_again.json()["error"]["code"] == "public_rate_limited"

    # An untrusted peer cannot rotate X-Forwarded-For to get fresh buckets.
    untrusted = TestClient(proxied, client=("198.51.100.40", 50000))
    first = untrusted.get(
        "/civiclegal",
        headers={"X-Forwarded-For": "203.0.113.20"},
    )
    assert first.status_code == 200
    second = untrusted.get(
        "/civiclegal",
        headers={"X-Forwarded-For": "203.0.113.21"},
    )
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "public_rate_limited"


def test_trailing_newline_path_cannot_bypass_public_policy_or_rate_limit() -> None:
    # Older Starlette releases route ``%0A`` (trailing newline) to the public
    # handler while the middleware sees a different path string. The middleware
    # must normalize the trailing newline so the OFF switch and rate limit still
    # apply on both old and new Starlette.
    operator_client = _operator_client()
    off = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": False},
    )
    assert off.status_code == 200

    client = _client("198.51.100.41")
    for path in (
        "/civiclegal%0A",
        "/llms.txt%0A",
        "/api/v1/public/openapi.json%0A",
    ):
        response = client.get(path)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "public_agents_disabled"
    for path, payload in PUBLIC_POST_ROUTES.items():
        response = client.post(path + "%0A", json=payload)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "public_agents_disabled"

    enabled = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": True, "rate_limit_per_minute": 1},
    )
    assert enabled.status_code == 200
    app.state.public_rate_limiter.reset()

    limited_client = _client("198.51.100.42")
    # First request consumes the single-request bucket (200 on old Starlette, 404 on
    # new Starlette where the router no longer matches the newline-suffixed path).
    first = limited_client.post(
        "/api/v1/civiclegal/search%0A",
        json=PUBLIC_POST_ROUTES["/api/v1/civiclegal/search"],
    )
    assert first.status_code in {200, 404}, first.text
    for _ in range(2):
        limited = limited_client.post(
            "/api/v1/civiclegal/search%0A",
            json=PUBLIC_POST_ROUTES["/api/v1/civiclegal/search"],
        )
        assert limited.status_code == 429, limited.text
        assert limited.json()["error"]["code"] == "public_rate_limited"

    # The newline trick also cannot bypass the rate limit on the public page.
    other = _client("198.51.100.43")
    first_page = other.get("/civiclegal%0A")
    assert first_page.status_code in {200, 404}, first_page.text
    second_page = other.get("/civiclegal%0A")
    assert second_page.status_code == 429
    assert second_page.json()["error"]["code"] == "public_rate_limited"


def test_trailing_slash_root_path_enforces_public_policy_rate_limit_and_mcp() -> None:
    # Real uvicorn builds scope['path'] as root_path + request path. With a
    # trailing-slash root_path ("--root-path /legal/") that yields a
    # double slash ("//civiclegal"), which must still normalize to
    # the public app path so the OFF switch, rate limit, and MCP gate hold.
    operator_client = _operator_client()
    minted = operator_client.post(
        "/api/v1/agent/tokens",
        headers=STAFF_HEADERS,
        json={"name": "trailing-slash-root-agent", "scopes": ["read"]},
    )
    assert minted.status_code == 201, minted.text
    token = minted.json()["bearer_token"]
    off = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"delegated_agents_enabled": True, "public_agents_enabled": False},
    )
    assert off.status_code == 200

    prefixed = TestClient(app, client=("198.51.100.31", 50000), root_path="/legal/")
    for path in (
        "/legal//civiclegal",
        "/legal//llms.txt",
        "/legal//api/v1/public/openapi.json",
    ):
        response = prefixed.get(path)
        assert response.status_code == 403, (path, response.text)
        assert response.json()["error"]["code"] == "public_agents_disabled"
    for path, payload in PUBLIC_POST_ROUTES.items():
        response = prefixed.post("/legal" + path, json=payload)
        assert response.status_code == 403, (path, response.text)
        assert response.json()["error"]["code"] == "public_agents_disabled"

    mcp = prefixed.post(
        "/legal//api/v1/agent/mcp",
        headers={"Authorization": f"Bearer {token}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert mcp.status_code == 200, mcp.text
    assert {tool["name"] for tool in mcp.json()["result"]["tools"]} == {"legal_health"}

    enabled = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": True, "rate_limit_per_minute": 1},
    )
    assert enabled.status_code == 200
    app.state.public_rate_limiter.reset()
    limited = TestClient(app, client=("198.51.100.32", 50000), root_path="/legal/")
    first = limited.post(
        "/legal//api/v1/civiclegal/search",
        json=PUBLIC_POST_ROUTES["/api/v1/civiclegal/search"],
    )
    assert first.status_code == 200, first.text
    for _ in range(2):
        blocked = limited.post(
            "/legal//api/v1/civiclegal/search",
            json=PUBLIC_POST_ROUTES["/api/v1/civiclegal/search"],
        )
        assert blocked.status_code == 429, blocked.text
        assert blocked.json()["error"]["code"] == "public_rate_limited"


def test_odd_root_path_values_enforce_public_policy_and_rate_limit() -> None:
    operator_client = _operator_client()
    off = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": False},
    )
    assert off.status_code == 200

    for index, root_path in enumerate(("legal", "legal/", "//legal", "/a//b")):
        wrapped = _UvicornRootPath(app, root_path)
        client = TestClient(wrapped, client=(f"198.51.100.{60 + index}", 50000))
        for path in ("/", "/civiclegal", "/api/v1/civiclegal/search"):
            if path.endswith("search"):
                response = client.post(
                    path,
                    json=PUBLIC_POST_ROUTES["/api/v1/civiclegal/search"],
                )
            else:
                response = client.get(path)
            assert response.status_code == 403, (root_path, path, response.text)
            assert response.json()["error"]["code"] == "public_agents_disabled"

    enabled = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": True, "rate_limit_per_minute": 1},
    )
    assert enabled.status_code == 200
    for index, root_path in enumerate(("legal", "legal/", "//legal", "/a//b")):
        app.state.public_rate_limiter.reset()
        wrapped = _UvicornRootPath(app, root_path)
        client = TestClient(wrapped, client=(f"198.51.100.{70 + index}", 50000))
        first = client.get("/civiclegal")
        assert first.status_code == 200, (root_path, first.text)
        second = client.get("/civiclegal")
        assert second.status_code == 429, (root_path, second.text)
        assert second.json()["error"]["code"] == "public_rate_limited"


def test_newline_root_path_cannot_bypass_public_policy() -> None:
    operator_client = _operator_client()
    off = operator_client.put(
        "/api/v1/agent/policy",
        headers=STAFF_HEADERS,
        json={"public_agents_enabled": False},
    )
    assert off.status_code == 200

    for index, root_path in enumerate(("/legal\n", "/legal\r\n")):
        wrapped = _UvicornRootPath(app, root_path)
        client = TestClient(wrapped, client=(f"198.51.100.{80 + index}", 50000))
        for path in (
            "/civiclegal",
            "/api/v1/civiclegal/search",
            "/api/v1/civiclegal/accessible-records/staff",
        ):
            if path == "/api/v1/civiclegal/search":
                response = client.post(path, json=PUBLIC_POST_ROUTES[path])
            else:
                response = client.get(path)
            assert response.status_code == 403, (root_path, path, response.text)
            assert response.json()["error"]["code"] == "public_agents_disabled"


def test_broken_utf8_text_returns_422_on_post_routes() -> None:
    client = _client("198.51.100.90")
    payloads = (
        ("/api/v1/civiclegal/search", {"query": "\ud800"}),
        ("/api/v1/civiclegal/search", {"query": "noise", "role": "\ud800"}),
        ("/api/v1/civiclegal/precedent", {"question": "\ud800"}),
        (
            "/api/v1/civiclegal/ordinance-comparison",
            {"proposed_title": "\ud800", "prior_citations": ["Ord. 1"]},
        ),
        (
            "/api/v1/civiclegal/ordinance-comparison",
            {"proposed_title": "Noise", "prior_citations": ["\ud800"]},
        ),
        ("/api/v1/civiclegal/citation-tracker", {"topic": "\ud800", "citations": ["Case 1"]}),
        ("/api/v1/civiclegal/citation-tracker", {"topic": "noise", "citations": ["\ud800"]}),
        ("/api/v1/civiclegal/memo", {"topic": "\ud800", "cited_sources": ["Code 8.12"]}),
        ("/api/v1/civiclegal/memo", {"topic": "noise", "cited_sources": ["\ud800"]}),
        ("/api/v1/civiclegal/litigation-hold", {"matter": "\ud800"}),
    )
    for path, payload in payloads:
        response = client.post(
            path,
            content=json.dumps(payload).encode("ascii"),
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 422, (path, response.text)


def test_unknown_role_returns_422_and_schema_lists_allowed_roles() -> None:
    allowed = ["resident", "staff", "clerk", "paralegal", "attorney", "city_attorney"]
    client = _client("198.51.100.99")
    for path in (
        "/api/v1/civiclegal/accessible-records/public",
        "/api/v1/civiclegal/accessible-records/bogus",
    ):
        response = client.get(path)
        assert response.status_code == 422, (path, response.text)
        detail = response.json()["detail"]
        assert detail["allowed_roles"] == allowed
    assert client.get("/api/v1/civiclegal/accessible-records/resident").status_code == 200
    assert client.get("/api/v1/civiclegal/accessible-records/STAFF").status_code == 200
    for path, payload in (
        ("/api/v1/civiclegal/search", {"query": "noise", "role": "bogus"}),
        ("/api/v1/civiclegal/precedent", {"question": "noise", "role": "bogus"}),
    ):
        response = client.post(path, json=payload)
        assert response.status_code == 422, (path, response.text)
        assert response.json()["detail"]["allowed_roles"] == allowed
    schema = client.get("/api/v1/public/openapi.json").json()
    parameters = schema["paths"]["/api/v1/civiclegal/accessible-records/{role}"]["get"][
        "parameters"
    ]
    role_param = next(parameter for parameter in parameters if parameter["name"] == "role")
    assert role_param["schema"]["enum"] == allowed
    assert "resident" in role_param["schema"]["description"]
    assert "caller-supplied" in role_param["schema"]["description"].lower()
    assert "not independently authenticated" in role_param["schema"]["description"].lower()
    full_schema = client.get("/openapi.json").json()
    for schema_name in ("SearchRequest", "PrecedentRequest"):
        role_schema = full_schema["components"]["schemas"][schema_name]["properties"]["role"]
        assert role_schema["enum"] == allowed, schema_name
        assert "caller-supplied" in role_schema["description"].lower(), schema_name
        assert "not independently authenticated" in role_schema["description"].lower(), schema_name


def test_non_finite_and_invalid_json_bodies_return_422_not_500() -> None:
    client = _client("198.51.100.96")
    path = "/api/v1/civiclegal/search"
    bodies = (
        b'{"query": NaN}',
        b'{"query": Infinity}',
        b'{"query": -Infinity}',
        b'{"query": "noise", "role": NaN}',
        json.dumps({"\ud800": "x"}).encode("ascii"),
        json.dumps({"query": 1, "\ud800": "x"}).encode("ascii"),
    )
    for body in bodies:
        response = client.post(path, content=body, headers={"Content-Type": "application/json"})
        assert response.status_code == 422, (body, response.status_code, response.text)


def test_invalid_utf8_bytes_return_422_or_400_not_500() -> None:
    client = _client("198.51.100.95")
    path = "/api/v1/civiclegal/search"
    text_plain = client.post(
        path,
        content=b"\xff\xfe",
        headers={"Content-Type": "text/plain"},
    )
    assert text_plain.status_code == 422, text_plain.text
    raw_json = client.post(
        path,
        content=b'{"query":"\xff"}',
        headers={"Content-Type": "application/json"},
    )
    assert raw_json.status_code == 400, raw_json.text


def test_deeply_nested_json_returns_400_or_422_without_input() -> None:
    client = _client("198.51.100.94")
    path = "/api/v1/civiclegal/search"
    for depth in (1100, 1500, 3000):
        body = b"[" * depth + b"]" * depth
        response = client.post(path, content=body, headers={"Content-Type": "application/json"})
        assert response.status_code in (400, 422), (
            depth,
            response.status_code,
            response.text[:200],
        )
        assert "input" not in response.text, (depth, response.text[:200])
        if response.status_code == 422:
            detail = response.json()["detail"]
            assert detail, depth
            assert all("input" not in error for error in detail), (depth, detail[:2])


def test_validation_error_handler_handles_very_deep_input_directly() -> None:
    import asyncio

    from fastapi import Request
    from fastapi.exceptions import RequestValidationError

    from civiclegal.main import _validation_error_handler

    deep: list[Any] = []
    current = deep
    for _ in range(5000):
        child: list[Any] = []
        current.append(child)
        current = child

    exc = RequestValidationError(
        [{"type": "value_error", "loc": ("body",), "msg": "bad", "input": deep}]
    )
    request = Request({"type": "http", "method": "POST", "path": "/", "headers": []})
    response = asyncio.run(_validation_error_handler(request, exc))
    assert response.status_code == 422
    payload = json.loads(response.body)
    detail = payload["detail"]
    assert detail
    assert all("input" not in error for error in detail)


def test_nul_character_returns_422_on_post_routes() -> None:
    client = _client("198.51.100.93")
    payloads = (
        ("/api/v1/civiclegal/search", {"query": "abc\x00def"}),
        ("/api/v1/civiclegal/search", {"query": "noise", "role": "staff\x00"}),
        ("/api/v1/civiclegal/precedent", {"question": "abc\x00def"}),
        (
            "/api/v1/civiclegal/ordinance-comparison",
            {"proposed_title": "Noise\x00", "prior_citations": ["Ord. 1"]},
        ),
        (
            "/api/v1/civiclegal/ordinance-comparison",
            {"proposed_title": "Noise", "prior_citations": ["Ord.\x001"]},
        ),
        ("/api/v1/civiclegal/citation-tracker", {"topic": "noise\x00", "citations": ["Case 1"]}),
        ("/api/v1/civiclegal/citation-tracker", {"topic": "noise", "citations": ["Case\x001"]}),
        ("/api/v1/civiclegal/memo", {"topic": "noise\x00", "cited_sources": ["Code 8.12"]}),
        ("/api/v1/civiclegal/memo", {"topic": "noise", "cited_sources": ["Code\x008.12"]}),
        ("/api/v1/civiclegal/litigation-hold", {"matter": "noise\x00"}),
    )
    for path, payload in payloads:
        response = client.post(path, json=payload)
        assert response.status_code == 422, (path, response.text)
