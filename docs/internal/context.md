# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–007, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

Sections 2 and 3 are complete. Cross-file traces retain locations for sources, local imports, helper calls and tool operations. The public repository review covered 15 files and 16 labels across five pinned scopes. [Public repository evaluation](../public-repository-evaluation.md) · [Implementation tracker](tracker.md)

Known issues and their starting points are indexed in [bugs.md](bugs.md).

Sections 4 and 5 are complete. All ten hosted Windows and Linux jobs passed on `b1635b0`, and the hosted SARIF and Markdown reports were verified. Section 5 added new content sources, filesystem approvals, graph guard evidence, tool-result flows, unsupported SDK diagnostics, and explicit nested import roots. AGT004 follows Tavily result URLs, including the pinned Deep Agents destination. The tracker now lists deferred decisions for the next milestone.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. Additional SDK adapters are deferred.
- The DOT graph comes from reported AGT006 paths and distinguishes data movement, available tool capabilities, and recognized approval controls.

## Last verified

The latest local run passed **290 tests** and matched **126 synthetic labels**. The latest pinned public run recorded one AGT004 true positive, nine true negatives, six unsupported observations, and five partial scans. [Release validation](../release-validation.md) · [Rule reference](../rules.md)
