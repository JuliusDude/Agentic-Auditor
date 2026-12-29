# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–009, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT or an offline HTML page. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

Review complete with 478 tests, 123 of 126 original labels and three hash-verified tutorial controls. Two controls returned partial diagnostics. The exact tuple probe reports AGT001 on line 9. The 2026-12-27 audit inserted an audit follow-up milestone before section 20. A1 through A9 are complete on `main` with 580 tests and unchanged evaluation outputs. A9 reports unquoted dotenv credentials, which the pinned benchmarks do not contain. Section 20 item 1 is done: `--graph-html` writes an offline page whose nodes link to trace locations (587 tests). Item 2 is done: SmolLM2 selected `send_email` under constrained decoding and the replay kept counts 1, 0, 1, 0 (592 tests). Section 20 is complete. Release 0.1.0 is documented in [release notes](../release-notes.md), with hosted CI and artifact checks at e631437. Section 21 resolved inherited `self.` methods through visible bases (21.1). It also traced loop-built tool results (21.2a) and resolved MCPAdapter lists over static FastMCP factories (21.2b). All 15 public scopes now complete and 619 tests pass. 21.3 is decided: the AGT005 notice labels stay frozen at 123 of 126. Step 5 is complete and 0.1.1 is tagged at 035b9fd. Resume with section 22 of the tracker, which holds the silent passes confirmed by the post-release audit, 22.1 is done (unsupported registration diagnostics). 22.2 is done (unregistered tools are inspected). 22.3 is done (notebooks, .pyw, build and dist diagnostics). 22.4 is done (loop fixpoint in operation analysis). 22.5 is done (try/except joins). Resume with 22.6.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. The OpenAI adapter recognizes explicit decorated tools and direct Runner calls.
- Pydantic instance tools and typed dependencies, bounded LangGraph paths, explicit Deep Agents subagents, static FastMCP tools and MCPAdapter lists over static factories are supported. Client-based MCP discovery and loops with branches stay partial.
- The DOT graph comes from reported AGT006 paths and distinguishes data movement, available tool capabilities, and recognized approval controls.

## Last verified

Section 19 passed 448 local tests. See the [patched benchmark](../../evaluation/patched_review.md) for three frozen scanner revisions. These advisory-informed controls overlap earlier examples and must stay separate from blind estimates.

Sections 16 through 18 passed 445 local tests and matched all 126 synthetic labels and four historical locations. Two untimed [public evaluations](../public-repository-evaluation.md#section-18-registration-recheck) agreed on 23 supported observations of 33 and 13 complete scopes of 15. Only AGT004 has a labelled positive.
