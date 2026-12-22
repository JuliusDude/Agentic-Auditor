# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–009, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

On bcff527 all ten [Windows and Ubuntu jobs](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50978388765) passed on Python 3.11 through 3.15. The [scan archive](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50978388918/artifacts/17513528550) matched SHA-256 `91ec0064e61d975dbfd0d47eefdebe08455d9f984880d5819d6e929c5a3fcc42`. Markdown confirmed 23 files scanned. SARIF passed schema validation with nine rules. Both reports showed zero findings. Next, start section 19 with published, patched cases and freeze labels before scoring.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. The OpenAI adapter recognizes explicit decorated tools and direct Runner calls.
- Pydantic instance tools and typed dependencies, bounded LangGraph paths, explicit Deep Agents subagents and static FastMCP tools are supported. Runtime MCP discovery and loop-built results remain partial.
- The DOT graph comes from reported AGT006 paths and distinguishes data movement, available tool capabilities, and recognized approval controls.

## Last verified

Sections 16 through 18 passed 445 local tests and matched all 126 synthetic labels and four historical locations. Two untimed [public evaluations](../public-repository-evaluation.md#section-18-registration-recheck) agreed on 23 supported observations of 33 and 13 complete scopes of 15. Only AGT004 has a labelled positive.
