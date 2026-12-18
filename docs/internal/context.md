# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–009, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

Verified all 696 frames of the 29-second 1280x720 replay and inspected each scene. SmolLM2 wrote the draft. The harness proposed delivery. Open coverage gaps include standalone framework tools and nested Pydantic invocations.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. The OpenAI adapter recognizes explicit decorated tools and direct Runner calls.
- The DOT graph comes from reported AGT006 paths and distinguishes data movement, available tool capabilities, and recognized approval controls.

## Last verified

The [release recheck](tracker.md#verification-log) at `aa0e2e0` passed all ten hosted Windows and Ubuntu jobs for Python 3.11 through 3.15. The archive digest matched. SARIF and Markdown reported a complete scan of 22 scanner files with zero findings.

All 29 focused checks, 373 local tests and 126 synthetic labels passed. The [section 11 recheck](../public-repository-evaluation.md#section-11-release-results) covers 20 of 33 observations. Eleven scopes completed and four were partial. Only AGT004 has a labelled positive. Keep the [section 7 baseline](../../evaluation/baseline-section-7.json) and original classifications frozen. AGT008 and AGT009 inspect recognized MCP command lines. Runtime tool discovery remains partial.
