# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–009, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

Review complete with 478 tests, 123 of 126 original labels and three hash-verified tutorial controls. Two controls returned partial diagnostics. The exact tuple probe reports AGT001 on line 9. The 2026-12-27 audit inserted an audit follow-up milestone before section 20. A1 through A8 are complete on branch `audit-follow-up` with 543 tests and unchanged evaluation outputs. It is not yet merged or pushed. Resume at A9, unquoted `.env` credentials, in the [current plan](current_plan.md), then continue section 20 with graph navigation.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. The OpenAI adapter recognizes explicit decorated tools and direct Runner calls.
- Pydantic instance tools and typed dependencies, bounded LangGraph paths, explicit Deep Agents subagents and static FastMCP tools are supported. Runtime MCP discovery and loop-built results remain partial.
- The DOT graph comes from reported AGT006 paths and distinguishes data movement, available tool capabilities, and recognized approval controls.

## Last verified

Section 19 passed 448 local tests. See the [patched benchmark](../../evaluation/patched_review.md) for three frozen scanner revisions. These advisory-informed controls overlap earlier examples and must stay separate from blind estimates.

Sections 16 through 18 passed 445 local tests and matched all 126 synthetic labels and four historical locations. Two untimed [public evaluations](../public-repository-evaluation.md#section-18-registration-recheck) agreed on 23 supported observations of 33 and 13 complete scopes of 15. Only AGT004 has a labelled positive.
