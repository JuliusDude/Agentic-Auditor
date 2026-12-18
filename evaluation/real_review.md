# Public repository review protocol

The [manifest](real_repositories.json) pins 26 files in 15 permissively licensed scopes. The original five scopes are a development sample with known results. Ten additional scopes were selected from public Python agent tutorials, tools and framework examples. Review only the pinned files as text. Their licenses and revisions are in the manifest. The sample includes an MCP configuration with two script launchers.

## Frozen review

Commit 9a2daab contains the [labels](real_labels.json) before the expanded run. Match rule, scope, file and line exactly. Require a unique identifier, unique location per rule, matching file inventory, SHA-256 and a nonempty source anchor. The two OpenAI prompt controls and ten new scopes supplement prior observations. Only the added scopes are blind to prior scan results.

A positive warrants review under the rule. A negative is a reviewed control. Unadjudicated observations have insufficient evidence for either classification. Support records whether the scanner covers the relevant operation or framework. A framework-independent credential check can be supported inside an otherwise unsupported project. Coverage changes require evidence from conformance tests or review, even when diagnostics disappear.

The sample has one AGT004 positive. For AGT001, AGT002, AGT003 and AGT005 through AGT009 the positive count is **none found** within these scopes. No rule reached the two-positive target. Avoid extrapolating from this sample to other repositories.

## Scoring and reproduction

Run `python -m evaluation.real --fetch --omit-timing` for the first run and omit `--fetch` for cached repetitions. Record the scanner Git revision and the digest of the manifest and labels with each run. Compare untimed JSON twice before publishing. Keep the original baseline under version control. Record support changes independently of classification and compare matched labels across revisions.

Use only supported binary classifications for precision (TP divided by TP plus FP) and recall (TP divided by TP plus FN). Show N/A for zero denominators. Report support over all observations. Count complete and partial scans by exit status over selected scopes. A complete scan describes the implemented checks and can include unsupported SDKs without diagnostics. List unmatched findings and alerts on excluded labels for review. Keep the 126 synthetic regression cases separate.
