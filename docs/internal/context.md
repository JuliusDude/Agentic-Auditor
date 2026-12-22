# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–009, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

Section 15 is complete. At f2e5a7a all ten hosted wheel builds, installs, test suites and CLI checks passed. Scan and gate passed. Archive 17511549572 matched its digest and contained valid nine-rule SARIF and Markdown. Start section 16 with Pydantic main guards.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. The OpenAI adapter recognizes explicit decorated tools and direct Runner calls.
- The DOT graph comes from reported AGT006 paths and distinguishes data movement, available tool capabilities, and recognized approval controls.

## Last verified

Section 15 passed 401 tests and all 126 original synthetic labels. The [historical recheck](../public-repository-evaluation.md#section-15-standalone-recheck) matched four of four targeted review locations. Ten additional locations remain unlabelled. The separate public set still has 20 supported observations of 33, with four partial scopes.

At `f2e5a7a`, the [matrix](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50974294198) passed all Windows and Ubuntu jobs on Python 3.11 through 3.15. The [report archive](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50974294202/artifacts/17511549572) matched SHA-256 `32eed1a1f99615a7064807cb88b9015c4619f3dfd40358f0da7377b3a260b469`. Both reports showed 22 files scanned and zero findings in auditor/.
