# Agentic Auditor issue log

Use this index to find affected code, reproduction notes, and related tracker items before searching the repository. For each new issue, record its status, expected and observed behavior, a reproduction or evidence, and the files or symbols to inspect first. Link the corresponding checklist item. When a fix passes verification, move the entry to **Resolved issues** with the result.

## Open issues

### BUG-001 · Async agent invocation silently drops AGT006

- **Expected** — The async support agent reports the same external-content flow as the synchronous fixture.
- **Observed** — Replacing the demo's synchronous invocation with `await support_agent.ainvoke(...)` left AGT005 present and dropped AGT006 without a diagnostic.
- **Reproduce** — Copy the bundled support fixture, make its `run` function asynchronous, replace `.invoke()` with `await .ainvoke()`, and scan the copy.
- **Start here** — [Invocation handling in analyze](auditor/analysis.py) and the [support fixture](demo/victim_agent/support.py).
- **Tracked work** — [Async invocation and coverage gaps](tracker.md#1-async-invocation-and-coverage-gaps).

### BUG-002 · Imported tools leave agent analysis incomplete

- **Expected** — A supported tool can be resolved when imported from another scanned local Python module.
- **Observed** — Registering a local imported function returned status 2 with an unresolved registered tool diagnostic.
- **Reproduce** — Move a tool into a separate local module, import it, register it with the agent, and scan both modules together.
- **Start here** — [Registration resolution in analyze](auditor/analysis.py) and the [scan entry point](auditor/scanner.py).
- **Tracked work** — [Cross-file Python analysis](tracker.md#2-cross-file-python-analysis).

## Resolved issues

Record the verification evidence here when an issue closes.
