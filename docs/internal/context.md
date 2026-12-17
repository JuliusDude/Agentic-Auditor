# Agentic Auditor project context

Agentic Auditor is an offline Python scanner for supported agent patterns. It detects AGT001–007, produces terminal and Markdown reports, offers review-only diffs for supported AGT001–005 cases, and exports reported AGT006 paths as Graphviz DOT. The bundled support-agent replay uses a scripted model and an in-memory outbox.

## Where to resume

Sections 2 and 3 are complete. Cross-file traces retain locations for sources, local imports, helper calls and tool operations. The public repository review covered 15 files and 16 labels across five pinned scopes. Section 4 begins with SARIF export. [Public repository evaluation](../public-repository-evaluation.md) · [Implementation tracker](tracker.md)

Known issues and their starting points are indexed in [bugs.md](bugs.md).

Section 4 implementation is complete. SARIF export, severity thresholds, GitHub Actions report preservation, and the Windows/Linux install matrix are in place. All 206 tests passed in a fresh Windows Python 3.13.7 environment, and the installed CLI worked outside the checkout. Hosted verification is blocked on push authorization for the configured GitHub repository and `main` branch. Resume with the push, then verify the hosted matrix and reports before starting section 5.

## Decisions and limits

- Scans analyze source offline and avoid importing or running the target project.
- Supported analysis covers recognized LangChain factories, local Python modules, and bounded helper calls. Broader source coverage, additional SDKs, and SARIF and CI integration are tracked work.
- The DOT graph comes from reported AGT006 paths. An edge after the invocation represents an available tool capability.

## Last verified

The latest working-tree test run passed **202 tests** and matched **126 synthetic labels**. The public evaluation recorded one AGT004 miss, six unsupported observations and one partial scan. A fresh install was verified on Windows with CPython 3.13.7 during release validation. [Release validation](../release-validation.md) · [Rule reference](../rules.md)
