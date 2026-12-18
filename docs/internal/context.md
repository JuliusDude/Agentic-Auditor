# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–007, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

LangChain adapter passed 305 tests and 126 labels. Two post-change runs matched all four pre-change formats for nine inputs (SHA-256 7cfe347f4f03…). Explicit tool lists still accept undecorated functions. Next, migrate the public labels in 7.1.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. Additional SDK adapters are deferred.
- The DOT graph comes from reported AGT006 paths and distinguishes data movement, available tool capabilities, and recognized approval controls.

## Last verified

Section 5 was pushed to GitHub `main` at `2e100b6`. All ten hosted Windows and Ubuntu jobs for Python 3.11–3.15 passed. The uploaded SARIF and Markdown reports both recorded a complete scan with zero findings. [Test matrix](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531687) · [Report archive](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531513/artifacts/17158094884)

The latest local run passed **290 tests** and matched **126 synthetic labels**. The latest pinned public run recorded one AGT004 true positive, nine true negatives, six unsupported observations, and five partial scans. [Release validation](../release-validation.md) · [Rule reference](../rules.md)
