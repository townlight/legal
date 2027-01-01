<a id="civiclegal-user-manual"></a>

# Townlight Legal User Manual

<a id="what-civiclegal-is"></a>

## What Townlight Legal Is

Townlight Legal helps authorized municipal legal staff work with the city's own legal record. It supports cited internal search, prior-action lookup, attorney-reviewed memo scaffolds, ordinance comparison checklists, litigation-hold candidate flags, optional saved memo/hold workpapers, and authority citation tracking.

Published version `0.1.2` is a foundation label under suite-wide release-recovery review. Do not promote it as production legal software until the recovery gates and a future v1.0.0 definition of done are complete.

Townlight Legal does not provide legal advice. It does not replace Westlaw, Lexis, outside counsel, court filing systems, e-discovery systems, or attorney judgment.

## Non-Technical Staff Guide

### Typical Workflow

1. Confirm your role and access tier before searching.
2. Search city records for a question, topic, ordinance, resolution, contract, or prior council action.
3. Review returned citations and excerpts.
4. Draft a memo outline or ordinance comparison checklist only for attorney review.
5. Flag possible litigation-hold candidates for attorney and records review.
6. Do not treat Townlight Legal output as legal advice or a final legal conclusion.

### Access-Tier Rules

- Public records may be visible to all roles.
- Staff records are for authorized staff.
- Attorney-tier records are for legal staff.
- Privileged/work-product records are intended to be isolated and controlled by the city attorney. In this foundation the sample records are fixed and the `role` parameter on the public lookup routes is caller-supplied and not independently authenticated; do not load real privileged records until an authenticated role check is added.

## IT / Technical Guide

```bash
python -m pip install "git+https://github.com/townlight/core.git@f55f4f5db382265e22aeda0d3dc0672a2af0e509"
python -m pip install -e ".[dev]"
python -m uvicorn civiclegal.main:app --host 127.0.0.1 --port 8140
```

Unreleased `main` depends on Townlight Core `townlight-core==1.3.0.dev7`; the released `v0.1.2` wheel used `civiccore==0.11.0`. Townlight Core is not published on PyPI, so install the pinned Core commit from GitHub before the editable install.

Primary endpoints:

- `GET /health` - service and Townlight Core version.
- `GET /civiclegal` - public sample UI.
- `POST /api/v1/civiclegal/search` - citation-first sample legal corpus search.
- `POST /api/v1/civiclegal/precedent` - sample prior-action precedent lookup.
- `POST /api/v1/civiclegal/ordinance-comparison` - ordinance comparison checklist.
- `POST /api/v1/civiclegal/citation-tracker` - authority citation tracking summary.
- `GET /api/v1/civiclegal/accessible-records/{role}` - role-filtered sample legal records.
- `POST /api/v1/civiclegal/memo` - attorney-reviewed memo draft.
- `GET /api/v1/civiclegal/memo/{memo_id}` - persisted memo retrieval when `CIVICLEGAL_WORKPAPER_DB_URL` is set.
- `POST /api/v1/civiclegal/litigation-hold` - litigation-hold preflight.
- `GET /api/v1/civiclegal/litigation-hold/{hold_id}` - persisted litigation-hold retrieval when `CIVICLEGAL_WORKPAPER_DB_URL` is set.

Set `CIVICLEGAL_WORKPAPER_DB_URL` to enable SQLAlchemy-backed attorney-review memo draft and litigation-hold preflight records. Leave it unset for deterministic stateless operation: the POST routes return `memo_id`/`hold_id` `null`, and the GET routes return actionable `503` persistence guidance. On unreleased `main`, when `CIVICLEGAL_WORKPAPER_DB_URL` is configured, all four persisted routes require the staff key (`X-CivicLegal-Staff-Key` matching `CIVICLEGAL_STAFF_API_KEY`) with `X-CivicLegal-Role: staff`; an unconfigured staff key returns `503`, and a missing/wrong role or key returns `403`. Released `0.1.2` does not protect these writes with a staff key.

Run the release gate:

```bash
bash scripts/verify-release.sh
```

The release gate checks documentation, placeholder imports, tests, Ruff, package build output, SHA256 sums, and package version.

## Agent-Ready Access (Unreleased `main`)

### Non-Technical Overview

Unreleased `main` adds a published discovery surface for automated assistants and search crawlers: `/robots.txt`, `/llms.txt`, and `/api/v1/public/openapi.json`. Public agent access is on by default and can be turned off by an operator; AI training crawlers and delegated operator agents are off by default. Operator controls are currently API-only on unreleased `main`; a dedicated Agent Access panel is pending.

### Technical

- Policy environment variables: `CIVICLEGAL_PUBLIC_AGENTS_ENABLED` (default `true`), `CIVICLEGAL_AI_TRAINING_ALLOWED` (default `false`), `CIVICLEGAL_DELEGATED_AGENTS_ENABLED` (default `false`), `CIVICLEGAL_AGENT_RATE_LIMIT_PER_MINUTE` (default `60`), and `CIVICLEGAL_AGENT_ACCESS_PATH`.
- Operator controls: `/api/v1/agent/policy`, `/api/v1/agent/tokens`, `/api/v1/agent/audit` require the `X-CivicLegal-Staff-Key` staff key (`CIVICLEGAL_STAFF_API_KEY`) with `X-CivicLegal-Role: staff`.
- Delegated agents: when enabled, scoped `tl_agent_...` Bearer tokens call `POST /api/v1/agent/mcp` (JSON-RPC 2.0) with the `legal_health` tool.
- Human-only gates: agent Bearer tokens are blocked on the persisted legal workpaper routes, operator controls, and API docs.
- Full reference: [docs/AGENT-API.md](docs/AGENT-API.md) and [docs/llms.txt](docs/llms.txt).

### Architecture

```mermaid
flowchart LR
  Client["Human visitor or agent client"] --> Discovery["Discovery: /robots.txt, /llms.txt, /api/v1/public/openapi.json"]
  Client --> Public["Public routes: /, /civiclegal, search, precedent, ordinance-comparison, citation-tracker, accessible-records"]
  Client --> AgentAPI["Operator controls: /api/v1/agent/policy, tokens, audit"]
  Client --> MCP["MCP: /api/v1/agent/mcp (agent Bearer token)"]
  Discovery --> Policy["AgentAccessStore sidecar policy + rate limit"]
  Public --> Policy
  AgentAPI --> StaffKey["Staff key: CIVICLEGAL_STAFF_API_KEY"]
  MCP --> Policy
  Public --> Legal["Townlight Legal API"]
  Legal --> Core["Townlight Core 1.3.0.dev7"]
  Legal --> DB["Optional memo/hold workpaper DB"]
```

## Supporting Architecture

![Townlight Legal architecture](docs/architecture-civiclegal.svg)

```mermaid
flowchart LR
  Attorney["City attorney or legal staff"] --> API["Townlight Legal FastAPI runtime"]
  API --> Core["Townlight Core 1.3.0.dev7"]
  API --> Workpapers["Optional persisted memo and litigation-hold workpapers"]
  API --> AgentReady["Agent-Ready discovery, policy, MCP, and audit"]
  API -. excluded .-> External["Legal advice, Westlaw/Lexis, court filing, e-discovery, live LLM calls"]
```

Townlight Legal v0.1.2 is conservative by design. The city attorney controls corpus access and privileged records in real deployments; in this foundation the sample records are fixed and the public lookup role parameter is caller-supplied and not independently authenticated, so do not load real privileged records until an authenticated role check is added. Townlight Legal filters records by access tier through shared Townlight Core search-access helpers, returns citations, and prepares review artifacts. Attorneys approve all legal work. Future releases can add live Townlight Code, Townlight Meetings, and Townlight Contracts imports without weakening the human-review and privilege boundaries.
