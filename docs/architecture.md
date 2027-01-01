<a id="civiclegal-architecture"></a>

# Townlight Legal Architecture

Townlight Legal v0.1.2 accepts city-controlled legal records, applies access-tier filtering, returns citation-first search/precedent outputs, creates attorney-reviewed drafting aids, and optionally persists memo and litigation-hold workpapers. Unreleased `main` is a deterministic FastAPI module over Townlight Core (`townlight-core==1.3.0.dev7`); released `v0.1.2` used `civiccore==0.11.0`.

![Townlight Legal architecture](architecture-civiclegal.svg)

```mermaid
flowchart LR
  Attorney["City attorney or legal staff"] --> API["Townlight Legal FastAPI runtime"]
  API --> Core["Townlight Core 1.3.0.dev7"]
  API --> Workpapers["Optional persisted memo and litigation-hold workpapers"]
  API --> AgentReady["Agent-Ready discovery, policy, MCP, and audit"]
  API -. excluded .-> External["Legal advice, Westlaw/Lexis, court filing, e-discovery, live LLM calls"]
```

## Current Components

- FastAPI runtime.
- Access-tier filtering through shared Townlight Core search-access helpers.
- Citation-first search and precedent lookup.
- Attorney-reviewed memo and ordinance comparison scaffolds.
- Litigation-hold candidate flagging.
- Citation tracker for attorney-maintained authorities.
- Optional SQLAlchemy-backed memo and litigation-hold workpaper persistence (`CIVICLEGAL_WORKPAPER_DB_URL`) with staff-key protection on all four persisted routes when the database is configured (`CIVICLEGAL_STAFF_API_KEY`, `X-CivicLegal-Staff-Key`, `X-CivicLegal-Role: staff`).
- Public sample UI and release gates.

## Agent-Ready Standard v1.0 (Unreleased `main`)

Unreleased `main` mounts the ForkCommons Agent-Ready Standard v1.0 surface at Level 3 (released `0.1.2` packages are Level 0):

```mermaid
flowchart TD
  Request["Incoming HTTP request"] --> PolicyGate["Public policy + rate-limit gate (runs first; applies to public routes and discovery)"]
  PolicyGate --> Discovery["/llms.txt, /api/v1/public/openapi.json"]
  PolicyGate --> Public["Public routes: /, /civiclegal, search, precedent, ordinance-comparison, citation-tracker, accessible-records"]
  Request -. "skips policy gate: /robots.txt, /health" .-> SelfHandled["Self-handled /health, /robots.txt"]
  Request -. "agent routes skip policy and human-only gates; own token/operator checks" .-> AgentRoutes["Agent routes: /api/v1/agent/policy, /tokens, /audit, /mcp"]
  AgentRoutes --> Store["AgentAccessStore sidecar (civiclegal.json)"]
  AgentRoutes --> StaffKey["Staff key: CIVICLEGAL_STAFF_API_KEY, X-CivicLegal-Role: staff"]
  Request -. "non-public routes" .-> HumanGate["Human-only gate: block tl_agent_ tokens on non-public routes"]
  HumanGate --> Protected["Saved memo/hold routes and API docs (/docs, /redoc, /openapi.json)"]
```

- Discovery: `/robots.txt`, `/llms.txt`, `/api/v1/public/openapi.json`.
- Policy: `CIVICLEGAL_PUBLIC_AGENTS_ENABLED`, `CIVICLEGAL_AI_TRAINING_ALLOWED`, `CIVICLEGAL_DELEGATED_AGENTS_ENABLED`, `CIVICLEGAL_AGENT_RATE_LIMIT_PER_MINUTE`, `CIVICLEGAL_AGENT_ACCESS_PATH`.
- Operator controls: API-only on unreleased `main`, staff-key authenticated.
- Delegated agents: scoped `tl_agent_...` Bearer tokens with the `legal_health` MCP tool.
- Human-only gates: persisted legal workpaper routes and API docs are blocked for agent Bearer tokens by the human-only gate; operator controls require the staff key.
- Public lookup `role` values: `resident`, `staff`, `clerk`, `paralegal`, `attorney`, `city_attorney` (case-insensitive; hyphens accepted for underscores). The role is caller-supplied and not independently authenticated in this foundation; unknown roles return `422` with `allowed_roles`.

## Boundaries

No legal advice, Westlaw/Lexis replacement, autonomous legal conclusions, court filing, e-discovery management, live LLM calls, live privileged corpus ingestion, or external legal-system connector runtime ships in v0.1.2.
