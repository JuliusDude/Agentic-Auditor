# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–009, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

Two untimed evaluation.patched runs matched byte for byte. Sections 15 and 18 each matched 10 of 10 supported labels with 7 unsupported and 9 extra alerts. Next, start section 20 with interactive graph navigation.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. The OpenAI adapter recognizes explicit decorated tools and direct Runner calls.
- Pydantic instance tools and typed dependencies, bounded LangGraph paths, explicit Deep Agents subagents and static FastMCP tools are supported. Runtime MCP discovery and loop-built results remain partial.
- The DOT graph comes from reported AGT006 paths and distinguishes data movement, available tool capabilities, and recognized approval controls.

## Last verified

Section 19 passed 448 local tests. See the [patched benchmark](../../evaluation/patched_review.md) for three frozen scanner revisions. These advisory-informed controls overlap earlier examples and must stay separate from blind estimates.

Sections 16 through 18 passed 445 local tests and matched all 126 synthetic labels and four historical locations. Two untimed [public evaluations](../public-repository-evaluation.md#section-18-registration-recheck) agreed on 23 supported observations of 33 and 13 complete scopes of 15. Only AGT004 has a labelled positive.
