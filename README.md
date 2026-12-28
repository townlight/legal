> **Parked foundation — outside the released Windows suite.** This repository contains exploratory/support code, not a completed Townlight product. It is not installed or supported by Windows 1.8.1.1. Historical examples, package names and dependency pins below describe this foundation and must not be used as current suite installation instructions. Use the [released Windows suite, current modules and acceptance limits](https://townlight.github.io/versions.html).

<a id="civiclegal"></a>

# Townlight Legal

Townlight Legal is a parked prototype, not part of the released suite, for privilege-aware, citation-first research across city records. [A Fork Commons project](https://forkcommons.org/townlight.html#parked-prototypes-not-in-the-windows-release).

Townlight Legal is the Townlight internal legal-record research support module. Published version 0.1.2 is a foundation label under suite-wide release-recovery review. It provides deterministic foundations for privilege-aware corpus filtering, citation-first search across city records, prior-action lookup, attorney-reviewed memo scaffolds, ordinance comparison checklists, litigation-hold candidate flags, optional database-backed legal workpapers, authority citation tracking, FastAPI runtime, docs, tests, browser QA, and release gates. Do not promote it as production legal software until the recovery gates and a future v1.0.0 definition of done are complete.

It is intentionally not legal advice, not Westlaw or Lexis, not a court-filing system, not an autonomous legal conclusion engine, and not an external legal-system connector. City attorneys control the corpus, approve outputs, and make all legal judgments.

## Available in v0.1.2

- Privilege-tier helpers for public, staff, attorney, and privileged records, now backed by the shared `townlight_core.search` access helpers.
- Citation-first cross-corpus search over supplied city legal records.
- Prior-action lookup with citation output and attorney-review boundary.
- Legal memo draft scaffolds that require attorney review.
- Optional SQLAlchemy-backed memo draft and litigation-hold workpaper records through `CIVICLEGAL_WORKPAPER_DB_URL`.
- Ordinance draft comparison checklists.
- Litigation-hold candidate flagging.
- Attorney-maintained statute/case citation tracking.
- FastAPI runtime with health, public landing page, and deterministic API endpoints.

## Not shipped yet

- Legal advice, Westlaw/Lexis replacement, autonomous legal conclusions, court filing, e-discovery management, live LLM calls, live privileged corpus ingestion, or external legal-system connector runtime.
- Live Townlight Code, Townlight Meetings, or Townlight Contracts imports. v0.1.2 models the handoff shapes and keeps them deterministic.

## Install

```bash
python -m pip install -e ".[dev]"
python -m uvicorn civiclegal.main:app --host 127.0.0.1 --port 8140
```

Townlight Legal v0.1.2 is pinned to `townlight-core==1.3.0.dev4`.

Set `CIVICLEGAL_WORKPAPER_DB_URL` to persist attorney-review memo drafts and litigation-hold preflight records. Without it, Townlight Legal remains deterministic and stateless.

## Documentation

- [User Manual](USER-MANUAL.md)
- [Architecture](docs/architecture.md)
- [Landing Page](docs/index.html)
- [Release Notes](CHANGELOG.md)

## License

Code: Apache-2.0. See [LICENSE](LICENSE) and [LICENSE-CODE](LICENSE-CODE).
Documentation: CC BY 4.0 ([LICENSE-DOCS](LICENSE-DOCS)).
