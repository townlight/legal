<a id="civiclegal-agent-notes"></a>

# Townlight Legal Agent Notes

Townlight Legal v0.1.2 is deterministic internal legal-record support only. Do not implement legal advice, autonomous legal conclusions, live LLM calls, court filing, e-discovery, or external legal-system connectors.

Use `townlight-core==1.3.0.dev6` and do not import from Townlight Core placeholder packages.

Agent-Ready wiring lives in `civiclegal/agent_ready.py` (mounted at the end of `civiclegal/main.py`). Keep `install-manifest.json`, `docs/AGENT-API.md`, and the generated `docs/llms.txt` in sync with the runtime routes, policy environment variables (`CIVICLEGAL_*`), and staff-key gates. All four persisted memo and litigation-hold routes keep the conditional staff-key dependency (`CIVICLEGAL_STAFF_API_KEY`, `X-CivicLegal-Staff-Key`, `X-CivicLegal-Role: staff`) when `CIVICLEGAL_WORKPAPER_DB_URL` is configured; without the database variable the POST routes remain stateless and public and the GET routes return `503` persistence guidance. Agent Bearer tokens must stay blocked on the persisted legal workpaper routes, operator controls, and API docs.

## CHECK TESTS TWICE RULE (Scott, Dec 10 2026) - every project, every agent, every time

Check every test twice before you run it, dispatch it, or build on it. Every time. No exceptions.
- Check 1: re-read the test against the code it tests. At each step: what process is running, what state exists, what happened just before (stops, restarts, in-memory vs saved state, timing, machine load).
- Check 2: confirm it another way before spending CI time, a long run, or money: a local run, a fixture test, or a written step-by-step trace.
- Only then run it. In your report, say what each check covered.
- Why: bad tests cost Scott time, usage, effort and money (Dec 10 2026: two rounds of hour-long CI exit runs failed only because of test mistakes a careful trace would have caught).
- Put this rule in every brief, handoff and prompt that you give to another agent.
