# Agentic Auditor issue log

Use this index to find affected code, reproduction notes, and related tracker items before searching the repository. For each new issue, record its status, expected and observed behavior, a reproduction or evidence, and the files or symbols to inspect first. Link the corresponding checklist item. When a fix passes verification, move the entry to **Resolved issues** with the result.

## Open issues

### BUG-002 · Imported tools leave agent analysis incomplete

- **Expected** — A supported tool can be resolved when imported from another scanned local Python module.
- **Observed** — Registering a local imported function returned status 2 with an unresolved registered tool diagnostic.
- **Reproduce** — Move a tool into a separate local module, import it, register it with the agent, and scan both modules together.
- **Start here** — [Registration resolution in analyze](auditor/analysis.py) and the [scan entry point](auditor/scanner.py).
- **Tracked work** — [Cross-file Python analysis](tracker.md#2-cross-file-python-analysis).
- **Progress** — The [module index](auditor/project.py) now records local definitions and duplicate module names. Registration still needs to resolve imports through the index.

## Resolved issues

### BUG-001 · Async agent invocation silently drops AGT006

- **Observed** — Replacing the demo's synchronous invocation with `await support_agent.ainvoke(...)` previously retained AGT005 and dropped AGT006 without a diagnostic.
- **Fixed** — Direct awaited invocation traces the same external input as the synchronous invocation. Tests cover returns, standalone calls, assignments, and a separate agent with no risky tools. [Invocation regression tests](tests/test_agent_invocation.py)
- **Verified** — All 4 invocation regressions and all 172 working-tree tests passed. The isolated patch also passed all 27 tests against the committed baseline.

### BUG-003 · Invoking a simple agent alias loses the registered tools

- **Fixed** — Direct assignment gives the new name the same tool bindings. Later rebinding of either name affects only that name. The registration trace retains the original tool-list location.
- **Verified** — All 10 invocation regressions and all 178 working-tree tests passed. The isolated patch passed all 33 tests against the committed baseline. [Alias regression tests](tests/test_agent_invocation.py)

### BUG-004 · Recognized unsupported agent calls can appear fully scanned

- **Fixed** — Recognized stream and batch calls, nested invocations and registrations, and unresolved invocation arguments produce file-and-line diagnostics. The scan returns status 2 and retains independent findings.
- **Verified** — All 15 invocation regressions and all 183 working-tree tests passed. The isolated patch passed all 38 tests against the committed baseline. [Diagnostic regression tests](tests/test_agent_invocation.py)
