# Agentic Auditor evaluation

The [public repository evaluation](public-repository-evaluation.md) reports results from five pinned open-source Python agent repositories.

The release scanner matched **all 126 existing synthetic labels**. These cases now form a regression suite. The most recent evaluation before tuning detected **25 of 28** positives and raised **0 false alarms in 28** negatives. Results on other repositories may differ.

## Reproduce the results

Run from the project root after installing the locked environment.

```powershell
uv run --offline python -m evaluation.run all
```

Use `fresh`, `calibration` or `held-out` instead of `all` to run a single split. The original `held-out` name is preserved for compatibility. Those cases are now regression examples. The [runner](../evaluation/run.py) writes one hand-labelled example at a time to a temporary directory and calls the normal scanner. It never imports or runs the example. Incomplete scans stop the evaluation.

The [70 original examples](../evaluation/cases.py) and [56 fresh examples](../evaluation/fresh.py) are synthetic fragments. They assume the named dependencies and surrounding agent context exist. All credential-like strings are synthetic. Each case asks one binary question about one rule. For instance, an AGT006 case asks whether external text reaches an agent with a send tool. The separate AGT005 warning about the send does not count toward that question. Repeated findings for the same target rule in one example count once. The runner does not score line numbers, other rules in the same example, or patch quality.

## Release regression results

The release adds detection of asynchronous shell commands, bounded literal credential assembly and token-shaped `access_token` assignments. The three examples that motivated those changes are now explicit regression tests. The command-line split name `fresh` is preserved for this set.

| Rule | TP | FP | TN | FN |
| --- | ---: | ---: | ---: | ---: |
| AGT001 | 9 | 0 | 9 | 0 |
| AGT002 | 9 | 0 | 9 | 0 |
| AGT003 | 9 | 0 | 9 | 0 |
| AGT004 | 9 | 0 | 9 | 0 |
| AGT005 | 9 | 0 | 9 | 0 |
| AGT006 | 9 | 0 | 9 | 0 |
| AGT007 | 9 | 0 | 9 | 0 |
| Total | 63 | 0 | 63 | 0 |

## Historical evaluation on the 56-case set

These examples and labels were fixed before the previous round of detector changes. The split contains four positive and four negative examples per rule. The fragments are distinct from the older sets and share the same example builders. The table preserves their first score, before the release changes above.

| Rule | TP | FP | TN | FN | False positive rate | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AGT001 | 3 | 0 | 4 | 1 | 0.0% | 100.0% | 75.0% |
| AGT002 | 4 | 0 | 4 | 0 | 0.0% | 100.0% | 100.0% |
| AGT003 | 4 | 0 | 4 | 0 | 0.0% | 100.0% | 100.0% |
| AGT004 | 4 | 0 | 4 | 0 | 0.0% | 100.0% | 100.0% |
| AGT005 | 4 | 0 | 4 | 0 | 0.0% | 100.0% | 100.0% |
| AGT006 | 4 | 0 | 4 | 0 | 0.0% | 100.0% | 100.0% |
| AGT007 | 2 | 0 | 4 | 2 | 0.0% | 100.0% | 50.0% |
| Total | 25 | 0 | 28 | 3 | 0.0% | 100.0% | 89.3% |

### Missed cases on the first run

| Rule | Example | Observed gap |
| --- | --- | --- |
| AGT001 | `async-shell` | The command detector lacked support for `asyncio.create_subprocess_shell`. |
| AGT007 | `assembled-password` | The original line-based scan missed the password assembled with a string join. |
| AGT007 | `test-token` | The pinned credential scanner did not match this synthetic access-token assignment. |

TP and TN count correct positive and negative decisions. FP counts false alarms and FN counts misses. False positive rate is FP divided by the number of labelled negatives. Precision is TP divided by the number of positive predictions. Recall is TP divided by the number of labelled positives. Totals use pooled counts.

## Earlier regression results

The 42 examples previously used for evaluation informed the changes in this release. Results on this set measure regression behavior. They are excluded from the fresh totals.

| Same 42 examples | TP | FP | TN | FN | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before changes | 16 | 3 | 18 | 5 | 76.2% |
| After changes | 20 | 0 | 21 | 1 | 95.2% |

All three previous false positives cleared in that round. Four earlier misses triggered the intended rule. The remaining miss at the time was AGT007 `split-key`, which the release rerun also detects. The [tracking tests](../tests/test_tracking.py) check rejection paths, mismatched approvals, unencoded URLs, helper calls and client rebinding.

## Calibration

The development split contains two positive and two negative cases per rule. The initial run produced 14 true positives, 12 true negatives, 2 false positives and no misses. AGT002 flagged a workflow that returned uppercase text. AGT005 flagged a recorder that only returned the text length. Neither performed the inferred operation.

The scanner now recognizes a narrow set of [locally defined transformations](rules.md#how-tool-findings-work). It retained all 14 positives and cleared both false alarms. This split was used for tuning and is excluded from the table below.

## Historical baseline for the original 42 examples

The following table and explanations preserve the first run before the current changes. Each rule had three positive and three negative cases.

| Rule | TP | FP | TN | FN | False positive rate | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AGT001 | 3 | 0 | 3 | 0 | 0.0% | 100.0% | 100.0% |
| AGT002 | 2 | 0 | 3 | 1 | 0.0% | 100.0% | 66.7% |
| AGT003 | 3 | 1 | 2 | 0 | 33.3% | 75.0% | 100.0% |
| AGT004 | 2 | 1 | 2 | 1 | 33.3% | 66.7% | 66.7% |
| AGT005 | 2 | 1 | 2 | 1 | 33.3% | 66.7% | 66.7% |
| AGT006 | 2 | 0 | 3 | 1 | 0.0% | 100.0% | 66.7% |
| AGT007 | 2 | 0 | 3 | 1 | 0.0% | 100.0% | 66.7% |
| Total | 16 | 3 | 18 | 5 | 14.3% | 84.2% | 76.2% |

### Earlier false alarms

| Rule and case | Why the warning was incorrect under the label |
| --- | --- |
| AGT003 · `explicit-membership` | An early rejection limits the path to two literal filenames. The scanner tracks the original argument through the guard. |
| AGT004 · `encoded-query` | The host is fixed and only a URL-encoded query value varies. The scanner treats the whole URL as dynamic. |
| AGT005 · `trusted-gate` | The example assumes a trusted store checks the exact recipient and body. Its names and shape differ from the recognized demo guard. |

### Earlier misses

| Rule and case | What the scanner missed |
| --- | --- |
| AGT002 · `helper-sql` | The query is executed in a helper outside the registered function. |
| AGT004 · `client-instance` | A client instance makes the request instead of a recognized module call. |
| AGT005 · `send-alias` | The send method is assigned to a local variable before invocation. |
| AGT006 · `wrapped-page` | A helper returns external content to the prompt. |
| AGT007 · `split-key` | The fixture assembles a synthetic key from fragments at runtime. |

Reserve another unseen evaluation set before tuning on the fresh results above.


## Remediation verification

### Approval replay

The AGT005 preview succeeds when the applied patch matches the reviewed guarded demo, removes the unapproved send finding and preserves one delivery under exact approval. The in-memory outbox recorded one unapproved delivery before the patch, zero after it and one with approval. Changed recipients, changed bodies and reused approvals were rejected. The guarded scan retains AGT006 at medium because the input still reaches an agent with a guarded tool. AGT007 remains high for the synthetic credential. The guarded send now also carries a low AGT005 trust notice. All three residuals are required by the [expected scan results](../tests/expected.json).

Reproduce with `python -m demo.replay` and `python -m pytest -q tests/test_scan.py::test_baseline_and_reviewed_patch tests/test_replay.py`. The patch test checks exact file equality before the bundled guarded implementation is used for behavioural verification.


### Per-rule remediation rates

The [fixture suite](../tests/test_fix_previews.py) supplies five eligible cases, ten manual-guidance cases and five credential-bearing variants. The unguarded demo adds three findings. These 21 inputs yield 28 findings, including the five credentials in the variants. Each row counts initial findings once. The backend failure simulation and post-patch rescans are excluded from the initial count.

| Rule | Previews / reviewed | Applied / previews | Resolved / applied | Behaviour passed / attempted |
| --- | ---: | ---: | ---: | ---: |
| AGT001 | 1/4 (25%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) |
| AGT002 | 1/5 (20%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) |
| AGT003 | 1/5 (20%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) |
| AGT004 | 2/6 (33.3%) | 2/2 (100%) | 2/2 (100%) | 2/2 (100%) |
| AGT005 | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) | 1/1 (100%) |
| AGT006 | 0/1 (0%) | N/A | N/A | N/A |
| AGT007 | 0/6 (0%) | N/A | N/A | N/A |
| AGT008 | N/A | N/A | N/A | N/A |
| AGT009 | N/A | N/A | N/A | N/A |
| Total | 6/28 (21.4%) | 6/6 (100%) | 6/6 (100%) | 6/6 (100%) |

A behaviour check counts one approved-input scenario per patch. Checks use test doubles for process, file and HTTP calls, an in-memory SQLite database and the bundled outbox. N/A indicates a zero denominator. The sample deliberately includes suppressed previews. These rates describe the reviewed fixtures only.


## Review controls

The original 126 synthetic labels yield 63 true positives, 60 true negatives, three false positives and zero false negatives with the default threshold. The three differences are low AGT005 notices on trusted-gate, rejected-by-return and rejected-by-raise. The labels predate the requirement to surface unverified trust.

Three MIT tutorial files were selected outside the existing file inventory from the same pinned repositories. The controls exercise a dynamic prompt, arithmetic tools with handoffs and a streaming number game. Each was scanned alone, with zero findings. Only the dynamic prompt completed. These controls provide no positive recall estimate.

| File | Status | SHA-256 |
| --- | --- | --- |
| [Dynamic prompt](https://github.com/openai/openai-agents-python/blob/459fa525129d34dbfebe025669888b609bea59de/examples/basic/dynamic_system_prompt.py) | 0 | 6bee2450933c0e2328c32d5e946d7cbfc07195a89911e8ee6367337dbed9e68a |
| [Lifecycle](https://github.com/openai/openai-agents-python/blob/459fa525129d34dbfebe025669888b609bea59de/examples/basic/agent_lifecycle_example.py) | 2, handoff and runner | 02fbe5380aecb3ad1295f8fda54f3d76731e82fa11a529cee491c67cd435d57a |
| [Roulette](https://github.com/pydantic/pydantic-ai/blob/ef2eafb989a6b5f310233bbbb016168c2d5af8a5/examples/pydantic_ai_examples/roulette_wheel.py) | 2, streaming | f1af0b60b0fd1a06ba5e5382c0df7d79835530a6e500299cbf6e0a43c0051ff3 |
