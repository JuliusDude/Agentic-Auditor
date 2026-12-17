# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–007, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

Section 2 is complete. The scanner traces imported tools and helpers from their defining modules, and the CLI reports equivalent findings for single-file and split fixtures. Section 3 starts with pinning and documenting the public repository evaluation scopes. [Implementation tracker](tracker.md)

Known issues and their starting points are indexed in [bugs.md](bugs.md).

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. Broader source coverage, additional SDKs, and SARIF and CI integration are tracked work.
- The DOT graph comes from reported AGT006 paths. An edge after the invocation represents an available tool capability.

## Last verified

The latest working-tree test run passed **199 tests**. The evaluator matched all **126 existing synthetic labels**. A fresh install was verified on Windows with CPython 3.13.7 during release validation. [Release validation](docs/release-validation.md) · [Rule reference](docs/rules.md)
