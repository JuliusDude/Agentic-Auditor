# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–007, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

The scanner indexes local Python modules and resolves registered tools imported from them. AGT006 traces report the registration and operation in their respective files. The next tracker item is following helper calls across imports. [Implementation tracker](tracker.md)

Known issues and their starting points are indexed in [bugs.md](bugs.md).

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis is primarily same-file Python and LangChain. Cross-file tools, broader source coverage, and SARIF and CI integration are tracked work.
- The DOT graph comes from reported AGT006 paths. An edge after the invocation represents an available tool capability.

## Last verified

The latest working-tree test run passed **195 tests**. The previous evaluator run matched all **126 existing synthetic labels**. A fresh install was verified on Windows with CPython 3.13.7 during release validation. [Release validation](docs/release-validation.md) · [Rule reference](docs/rules.md)
