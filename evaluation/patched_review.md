# Patched release review

The selection is advisory-informed and overlaps prior training examples. It is a frozen regression comparison with independent manual labels, unsuitable for estimating prevalence or generalization. The [RequestsToolkit advisory](https://github.com/advisories/GHSA-h5gc-rm8j-5gpr) identifies langchain-community 0.0.28 and the [file search advisory](https://github.com/advisories/GHSA-gr75-jv2w-4656) identifies langchain 1.3.9 as patched releases. Both wheels declare MIT. The capability labels describe source operations when enabled and make no judgment about exploitability or patch effectiveness.

Labels were committed at 37045f9. Review units are exact rule, wheel-relative file and line. Declarative toolkit settings, utility functions, middleware and paths requiring inherited dispatch are outside the standalone adapter. The pre-section-15 scanner lacks standalone support. Both later revisions support directly declared BaseTool operations. A missed supported operation counts as FN even when control flow is complex. A matching alert on an unsupported observation remains unreviewed. All other alerts outside reviewed locations are counted separately.

Coverage divides supported observations by all labelled observations. Accuracy uses only supported positives and negatives. Precision uses TP and FP, recall uses TP and FN. Empty denominators are null. The two later revisions share a support set. The earlier revision has no accuracy denominator. Do not combine these rates with the blind repository set.

Use the two wheel filenames in patched.json from [PyPI community](https://pypi.org/project/langchain-community/0.0.28/#files) and [PyPI LangChain](https://pypi.org/project/langchain/1.3.9/#files). Keep wheels outside the source tree in a cache. Never install or import the reviewed packages.

## Reproduction

Use a full Git checkout with the project dependencies and both pinned wheels. From the repository root run `python -m evaluation.patched --cache PATH`. Compare the parsed JSON with [the frozen results](patched_results.json). The command reads local Git archives for each scanner, checks the source inventory, and runs each snapshot in its own Python process. It fails on missing wheels, changes to hashed inputs, invalid anchors, incomplete scans or diagnostics. Hosted tests skip the cached comparison when the wheels are absent.

## Results

Two untimed serializations matched exactly. Revision b661777 supported 0 of 17 observations, leaving accuracy undefined. Both 4e31711 and d55b54d supported 10 of 17 (58.8%) and matched seven positive and three negative labels. Each produced nine additional unreviewed alerts. The following table applies to both later revisions.

| Rule | Supported | TP | TN | FP | FN | Unsupported | Accuracy | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| AGT001 | 1/3 | 1 | 0 | 0 | 0 | 2 | 100.0% | 100.0% | 100.0% |
| AGT002 | 3/3 | 1 | 2 | 0 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| AGT003 | 0/3 | 0 | 0 | 0 | 0 | 3 | n/a | n/a | n/a |
| AGT004 | 4/6 | 4 | 0 | 0 | 0 | 2 | 100.0% | 100.0% | 100.0% |
| AGT005 | 2/2 | 1 | 1 | 0 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| AGT006 | no labels | 0 | 0 | 0 | 0 | 0 | n/a | n/a | n/a |
| AGT007 | no labels | 0 | 0 | 0 | 0 | 0 | n/a | n/a | n/a |
| AGT008 | no labels | 0 | 0 | 0 | 0 | 0 | n/a | n/a | n/a |
| AGT009 | no labels | 0 | 0 | 0 | 0 | 0 | n/a | n/a | n/a |

The only supported HTTP cases here are positives. File path observations need inherited resolution or middleware analysis. No labelled examples cover agent ingress, credentials or MCP configuration in these scopes. There is no evidence here of an accuracy increase between sections 15 and 18.

## Addendum: inherited path resolvers (unscored)

This addendum does not change the frozen protocol, labels or results above. On 2026-12-29 the current scanner was run directly on the materialized scopes, outside `python -m evaluation.patched`, which scores only the three frozen revisions.

| Observation | Label | Current scanner |
|---|---|---|
| r3-file_management-39 (`read.py:39`) | positive | AGT003 medium at the labelled line |
| r3-file_management-45 (`write.py:45`) | positive | AGT003 high at the labelled line |
| r3-middleware-38 (`file_search.py:38`) | negative | No finding |

Revisions 4e31711 and d55b54d already raised alerts at both positive locations, which the frozen protocol records as unreviewed. The resolver `BaseFileToolMixin.get_relative_path` lives in `file_management/utils.py`, which is outside the pinned file set. The scanner therefore cannot see the base and treats the call as passing its argument through. Adding the unmodified `utils.py` from the same wheel beside a copy of the tool still produced the read finding, because `root_dir` defaults to `None` and the resolver returns the input path. Base-class resolution added after the frozen revisions clears visible resolvers that return a fixed path. tests/test_standalone.py covers that case and the rest of the dispatch rules. A future frozen revision should score the `inherited` scope as supported, with new labels committed before scoring.

