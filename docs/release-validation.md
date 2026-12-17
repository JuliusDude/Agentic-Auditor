# Release validation

Validated on Windows with CPython 3.13.7 in a fresh, locked, non-editable installation. The installed CLI ran from outside the checkout against a disposable scan target with spaces in its path. Its scan and replay processes blocked outbound connections and name resolution during the smoke checks.

| Check | Observed result |
| --- | --- |
| Regression tests | All 168 passed. The suite covers positive and negative paths, graph output and diff previews, including the two-agent counterexample. |
| Exit status and partial results | The installed CLI returned 0 for a clean fixture, 1 for findings and 2 for invalid Python. The suite also covers permission-denied reads, oversized input, unresolved registration and backend failure. |
| Scan side effects | The target file inventory and hashes matched before and after both baseline scans. |
| Stable output and redaction | Terminal output, Markdown and DOT matched byte for byte across repeated scans. Captured output and the patch omitted the synthetic credential. Control characters and Markdown fences remained inert in report labels. |
| Patch and replay | The approval patch applied to a disposable copy and produced the checked-in guarded variant. Replay yielded one unapproved baseline send, zero unapproved guarded sends and one approved guarded send. The rescan retained AGT006 at medium and AGT007 at high. |
| Labelled results | 63 true positives, 63 true negatives, zero false positives and zero misses on the 126 existing synthetic examples. [Per-rule results](evaluation.md) |
| Release artifacts | [Example Markdown report](example-report.md), [sample permission graph](demo-permissions.dot), [recorded walkthrough](demo-walkthrough.mp4) and [rule reference](rules.md) |

## Reproduce the checks

```powershell
uv sync --locked
uv run --offline python -m pytest -q
uv run --offline python -m evaluation.run all
uv run --offline python -m demo.replay
uv run --offline agent-auditor scan demo/victim_agent --show-fixes --markdown baseline.md --graph baseline.dot
uv run --offline agent-auditor scan demo/guarded --graph guarded.dot
```

Choose new output paths. The demo scans intentionally return status 1 because they report findings.

## Boundaries

The release run covers Windows and Python 3.13.7. A wider Python and operating-system matrix and evaluation on real repositories remain outside this run. The permission graph follows reported AGT006 paths. Cross-file analysis, broader SDK and MCP permission support, SARIF and CI packaging remain future milestones. Rules with unsupported fix shapes provide review guidance.
