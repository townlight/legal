# Changelog

## [Unreleased]

License note: versions already released keep the license they shipped with (AGPL-3.0-only); new versions are Apache-2.0 for code and CC BY 4.0 for documents.

### Added

- Suite-wide release-recovery status, audit-full packet, browser QA evidence, and regression checks that keep the published v0.1.2 label provisional.

### Changed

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
