# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–007, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

Exclude exact Python tutorial placeholders while retaining other credentials. Focused checks passed and the full suite recorded 361 passed with 126 synthetic matches. Next, check malformed JSON diagnostics.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. The OpenAI adapter recognizes explicit decorated tools and direct Runner calls.
- The DOT graph comes from reported AGT006 paths and distinguishes data movement, available tool capabilities, and recognized approval controls.

## Last verified

Section 5 was pushed to GitHub `main` at `2e100b6`. All ten hosted Windows and Ubuntu jobs for Python 3.11–3.15 passed. The uploaded SARIF and Markdown reports both recorded a complete scan with zero findings. [Test matrix](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531687) · [Report archive](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531513/artifacts/17158094884)

The latest local run passed **330 tests** and matched **126 synthetic labels**. The [section 7 baseline](../../evaluation/baseline-section-7.json) includes 14 supported and 19 unsupported observations. One positive, 12 negatives and one false positive were scored. Two additional alerts await review. Ten scans completed and five were partial. Only AGT004 has a labelled positive. Preserve the frozen labels when comparing future changes.
