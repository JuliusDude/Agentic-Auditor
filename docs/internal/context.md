# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–009, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

GitHub Actions at f83fccc passed all ten clean wheel builds, installations, pytest and installed CLI checks on Windows and Ubuntu with Python 3.11–3.15 (run 50228015820). Scan, upload and exit gate passed in run 50228015767. Next, validate the uploaded archive.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. The OpenAI adapter recognizes explicit decorated tools and direct Runner calls.
- The DOT graph comes from reported AGT006 paths and distinguishes data movement, available tool capabilities, and recognized approval controls.

## Last verified

Section 5 was pushed to GitHub `main` at `2e100b6`. All ten hosted Windows and Ubuntu jobs for Python 3.11–3.15 passed. The uploaded SARIF and Markdown reports both recorded a complete scan with zero findings. [Test matrix](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531687) · [Report archive](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531513/artifacts/17158094884)

All 373 local tests and 126 synthetic labels passed. The [section 9 recheck](../public-repository-evaluation.md#section-9-recheck) covers 20 of 33 observations. Eleven scopes completed and four were partial. Only AGT004 has a labelled positive. Keep the [section 7 baseline](../../evaluation/baseline-section-7.json) and original classifications frozen. AGT008 and AGT009 inspect recognized MCP command lines. Runtime tool discovery remains partial.
