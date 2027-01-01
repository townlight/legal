# Changelog

## [Unreleased]

License note: versions already released keep the license they shipped with (AGPL-3.0-only); new versions are Apache-2.0 for code and CC BY 4.0 for documents.

### Added

- ForkCommons Agent-Ready Standard v1.0 surface on unreleased `main`: discovery endpoints (`/robots.txt`, `/llms.txt`, `/api/v1/public/openapi.json`), operator policy and rate-limit controls (`/api/v1/agent/policy`, `/api/v1/agent/tokens`, `/api/v1/agent/audit`), scoped delegated `tl_agent_...` Bearer tokens and the `POST /api/v1/agent/mcp` JSON-RPC endpoint with the `legal_health` tool, and an `install-manifest.json` (released `0.1.2` Level 0, unreleased `main` Level 3).
- Staff-key protection (`CIVICLEGAL_STAFF_API_KEY`, `X-CivicLegal-Staff-Key`, `X-CivicLegal-Role: staff`) for all four persisted memo and litigation-hold routes when `CIVICLEGAL_WORKPAPER_DB_URL` is configured; without the database variable the POST routes remain stateless and public and the GET routes return `503` persistence guidance.
- Agent API guide (`docs/AGENT-API.md`) and generated `docs/llms.txt`.
- Suite-wide release-recovery status, audit-full packet, browser QA evidence, and regression checks that keep the published v0.1.2 label provisional.

### Changed

- Bumped the Townlight Core pin to `townlight-core==1.3.0.dev6` and raised the FastAPI lower bound to `fastapi>=0.135.0,<1.0.0`.
- Hardened Agent-Ready middleware to strip odd `root_path` values literally so the public OFF switch and rate limit stay fail-closed; the public policy and rate-limit checks now apply to every public agent read route instead of an allow-list.
- Install instructions now install the pinned Townlight Core git commit before the editable install (Townlight Core is not published on PyPI).
- Request text fields reject unpaired UTF-8 surrogates with 422, empty `CIVICLEGAL_WORKPAPER_DB_URL` is treated as unset, and invalid database URLs or database errors on persisted routes return an actionable 503.
- Unknown legal roles on `search`, `precedent`, and `accessible-records/{role}` now return `422` with `allowed_roles` instead of `500`, and the public OpenAPI schema lists the allowed roles (`resident`, `staff`, `clerk`, `paralegal`, `attorney`, `city_attorney`). The role parameter is caller-supplied and not independently authenticated; docs now say so.
- Non-finite JSON numbers (`NaN`, `Infinity`, `-Infinity`), surrogate object keys, invalid UTF-8 `text/plain` bodies, and deeply nested JSON no longer return `500` (they return `422` or `400`; very deep JSON drops `input` from the error details, while other validation errors may echo the offending value); NUL characters in request fields and persisted `memo_id`/`hold_id` path values return `422`. Database-layer `UnicodeDecodeError` on persisted routes returns `503`, and the workpaper engine uses `hide_parameters=True`.
- Corrected release-vs-main dependency wording: unreleased `main` uses `townlight-core==1.3.0.dev6` while released `v0.1.2` used `civiccore==0.11.0`; fixed the architecture diagram gate order and `/robots.txt` exemption; added missing docs to the sdist.
- Added a regression test for a missing database driver (`ImportError` returns actionable `503`) and included the remaining gate documents in the sdist so `scripts/verify-docs.sh` passes inside the source package.
- Clarified that staff-key protection for persisted legal workpaper routes is unreleased `main` only and released `0.1.2` does not protect those writes; updated the architecture diagram to v0.1.2 and split MCP from operator controls in the user-manual diagram.
- Updated README, user manual, architecture, landing page, public UI, and CI for the Agent-Ready surface, pinned GitHub Actions, and the current Windows 1.13.0.3 suite boundary.
- Removed the hidden CI CivicCore preinstall so fresh installs must resolve the published CivicCore v0.11.0 release wheel through package metadata.
- Updated release verification to prefer `python3` before `python` and removed the WindowsApps fallback from the WSL/Ubuntu release path.

## [0.1.2] - 2026-04-29

### Changed

- Privilege-tier filtering now reuses the shared `civiccore.search` access helpers instead of local-only access comparisons.
- Dependency alignment moved CivicLegal to the published `civiccore` v0.11.0 release wheel.
- Updated verification scripts, runtime tests, package metadata, and current-facing docs for the v0.1.2 release.

## [0.1.1] - 2026-04-28

### Added

- Optional SQLAlchemy-backed memo draft and litigation-hold workpaper records via `CIVICLEGAL_WORKPAPER_DB_URL`.
- Legal memo and litigation-hold retrieval endpoints for persisted records.

### Changed

- Dependency-alignment release: moved CivicLegal to `civiccore==0.3.0` while preserving the existing v0.1.0 runtime foundation behavior.
- Updated CI, verification gates, package metadata, docs, runtime tests, landing page, and public UI labels for the v0.1.1 release.

## [0.1.0] - 2026-04-27

### Added

- CivicLegal package, FastAPI runtime, privilege-aware corpus filtering, citation-first search, precedent lookup, memo scaffolds, ordinance comparison, litigation-hold candidate flags, citation tracking, docs, tests, browser QA, and release gates.

### Not Shipped

- Legal advice, Westlaw/Lexis replacement, autonomous legal conclusions, court filing, e-discovery management, live LLM calls, live privileged corpus ingestion, or external legal-system connector runtime.
