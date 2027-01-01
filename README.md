> **Parked foundation — outside the released Windows suite.** This repository contains exploratory/support code, not a completed Townlight product. It is not installed or supported by Windows 1.13.0.3. Historical examples, package names and dependency pins below describe this foundation and must not be used as current suite installation instructions. Use the [released Windows suite, current modules and acceptance limits](https://townlight.org/).

<a id="civiclegal"></a>

# Townlight Legal

Townlight Legal is a parked prototype, not part of the released suite, for privilege-aware, citation-first research across city records. [A Fork Commons project](https://forkcommons.org/townlight.html#parked-prototypes-not-in-the-windows-release).

Townlight Legal is the Townlight internal legal-record research support module. Published version 0.1.2 is a foundation label under suite-wide release-recovery review. It provides deterministic foundations for privilege-aware corpus filtering, citation-first search across city records, prior-action lookup, attorney-reviewed memo scaffolds, ordinance comparison checklists, litigation-hold candidate flags, optional database-backed legal workpapers, authority citation tracking, FastAPI runtime, docs, tests, browser QA, and release gates. Do not promote it as production legal software until the recovery gates and a future v1.0.0 definition of done are complete.

It is intentionally not legal advice, not Westlaw or Lexis, not a court-filing system, not an autonomous legal conclusion engine, and not an external legal-system connector. City attorneys control the corpus, approve outputs, and make all legal judgments. In this foundation the sample records are fixed and the `role` parameter on the public lookup routes is caller-supplied and not independently authenticated; do not load real privileged records until an authenticated role check is added.

## Available in v0.1.2

- Privilege-tier helpers for public, staff, attorney, and privileged records, now backed by the shared `townlight_core.search` access helpers.
- Citation-first cross-corpus search over supplied city legal records.
- Prior-action lookup with citation output and attorney-review boundary.
- Legal memo draft scaffolds that require attorney review.
- Optional SQLAlchemy-backed memo draft and litigation-hold workpaper records through `CIVICLEGAL_WORKPAPER_DB_URL`.
- Staff-key protection (`CIVICLEGAL_STAFF_API_KEY`, `X-CivicLegal-Staff-Key`, `X-CivicLegal-Role: staff`) for all four persisted memo and litigation-hold routes when `CIVICLEGAL_WORKPAPER_DB_URL` is configured (unreleased `main` only; released `0.1.2` does not protect these writes); without the database variable the POST routes remain stateless and public and the GET routes return persistence guidance.
- Ordinance draft comparison checklists.
- Litigation-hold candidate flagging.
- Attorney-maintained statute/case citation tracking.
- ForkCommons Agent-Ready Standard v1.0 discovery and policy surface on unreleased `main` (`/robots.txt`, `/llms.txt`, `/api/v1/public/openapi.json`, `/api/v1/agent/*`); the released `0.1.2` package is Level 0 and the unreleased `main` is Level 3. See [docs/AGENT-API.md](docs/AGENT-API.md) and [docs/llms.txt](docs/llms.txt).
- FastAPI runtime with health, public landing page, deterministic API endpoints, docs, tests, browser QA, and release gates.

## Not shipped yet

- Legal advice, Westlaw/Lexis replacement, autonomous legal conclusions, court filing, e-discovery management, live LLM calls, live privileged corpus ingestion, or external legal-system connector runtime.
- Live Townlight Code, Townlight Meetings, or Townlight Contracts imports. v0.1.2 models the handoff shapes and keeps them deterministic.
- Staff SSO, attorney approval queues, and official court filing workflows. Released `0.1.2` does not protect persisted writes with a staff key; unreleased `main` adds staff-key protection when the database is configured, and later releases will expand workflow auth.

## Install

```bash
python -m pip install "git+https://github.com/townlight/core.git@f55f4f5db382265e22aeda0d3dc0672a2af0e509"
python -m pip install -e ".[dev]"
python -m uvicorn civiclegal.main:app --host 127.0.0.1 --port 8140
```

Unreleased `main` is pinned to Townlight Core `townlight-core==1.3.0.dev7`; the released `v0.1.2` wheel was built against `civiccore==0.11.0`. Townlight Core is not published on PyPI, so install the pinned Core commit from GitHub before the editable install.

## API Surface

- `GET /` returns honest current-state metadata and roadmap boundary.
- `GET /health` returns runtime and Townlight Core version status.
- `GET /civiclegal` renders the public module overview.
- `POST /api/v1/civiclegal/search` returns citation-first sample legal corpus search results.
- `POST /api/v1/civiclegal/precedent` returns a sample prior-action precedent lookup.
- `POST /api/v1/civiclegal/ordinance-comparison` returns an ordinance comparison checklist.
- `POST /api/v1/civiclegal/citation-tracker` returns an authority citation tracking summary.
- `GET /api/v1/civiclegal/accessible-records/{role}` returns role-filtered sample legal records.
- `POST /api/v1/civiclegal/memo` returns an attorney-reviewed memo draft and a `memo_id` when persistence is configured.
- `GET /api/v1/civiclegal/memo/{memo_id}` retrieves a persisted memo draft when `CIVICLEGAL_WORKPAPER_DB_URL` is configured.
- `POST /api/v1/civiclegal/litigation-hold` returns a litigation-hold preflight and a `hold_id` when persistence is configured.
- `GET /api/v1/civiclegal/litigation-hold/{hold_id}` retrieves a persisted litigation-hold record when `CIVICLEGAL_WORKPAPER_DB_URL` is configured.
- `GET /robots.txt`, `GET /llms.txt`, `GET /api/v1/public/openapi.json` expose Agent-Ready discovery on unreleased `main`.
- `/api/v1/agent/policy`, `/api/v1/agent/tokens`, `/api/v1/agent/audit`, and `POST /api/v1/agent/mcp` expose operator-managed delegated agent access on unreleased `main` (default off; staff key required for operator controls).

## Optional Persistence And Staff Auth

Set `CIVICLEGAL_WORKPAPER_DB_URL` to enable local SQLAlchemy-backed memo draft and litigation-hold workpaper records:

```bash
export CIVICLEGAL_WORKPAPER_DB_URL="sqlite+pysqlite:///./civiclegal.db"
```

Without the database variable, Townlight Legal remains deterministic and stateless: the two POST routes return `memo_id`/`hold_id` `null`, and the two GET routes return actionable `503` persistence guidance.

On unreleased `main`, when `CIVICLEGAL_WORKPAPER_DB_URL` is configured, all four persisted routes (`POST /api/v1/civiclegal/memo`, `GET /api/v1/civiclegal/memo/{memo_id}`, `POST /api/v1/civiclegal/litigation-hold`, `GET /api/v1/civiclegal/litigation-hold/{hold_id}`) require the staff key (`X-CivicLegal-Staff-Key` matching `CIVICLEGAL_STAFF_API_KEY`) with `X-CivicLegal-Role: staff`; an unconfigured staff key returns `503`, and a missing/wrong role or key returns `403`. Released `0.1.2` does not protect these writes with a staff key.

## Agent-Ready Standard v1.0

Unreleased `main` implements the [ForkCommons Agent-Ready Standard v1.0](https://github.com/forkcommons/.github/blob/main/docs/AGENT-READY-STANDARD.md) at Level 3 (released `0.1.2` packages are Level 0). Discovery endpoints are `/robots.txt`, `/llms.txt`, and `/api/v1/public/openapi.json`. Operator policy is controlled by `CIVICLEGAL_PUBLIC_AGENTS_ENABLED` (default on), `CIVICLEGAL_AI_TRAINING_ALLOWED` (default off), `CIVICLEGAL_DELEGATED_AGENTS_ENABLED` (default off), `CIVICLEGAL_AGENT_RATE_LIMIT_PER_MINUTE` (default 60), and the `CIVICLEGAL_AGENT_ACCESS_PATH` sidecar (default `%LOCALAPPDATA%\CivicSuite\agent-access\civiclegal.json` on Windows or `~/.local/state/townlight/agent-access/civiclegal.json` elsewhere). Operator controls are API-only on unreleased `main` and require the staff key (`CIVICLEGAL_STAFF_API_KEY`, `X-CivicLegal-Staff-Key`, `X-CivicLegal-Role: staff`). Agent Bearer tokens are blocked on the persisted legal workpaper routes, operator controls, and API docs. See [docs/AGENT-API.md](docs/AGENT-API.md) for the full route, policy, and MCP reference.

## Documentation

- [User Manual](USER-MANUAL.md)
- [Architecture](docs/architecture.md)
- [Agent API & Discovery Guide](docs/AGENT-API.md)
- [LLM Discovery File](docs/llms.txt)
- [Landing Page](docs/index.html)
- [Release Notes](CHANGELOG.md)

## License

Code: Apache-2.0. See [LICENSE](LICENSE) and [LICENSE-CODE](LICENSE-CODE).
Documentation: CC BY 4.0 ([LICENSE-DOCS](LICENSE-DOCS)).
