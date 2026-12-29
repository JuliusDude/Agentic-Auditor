# Public repository evaluation

## Section 11 release results

The [release snapshot](../evaluation/release-section-11.json) at `edef4d4` reproduced the section 9 counts in two untimed runs. [Remediation rates](evaluation.md#per-rule-remediation-rates) use a separate set of reviewed patches.

| Rule | TP | FP | TN | FN | Unsupported | Unadjudicated | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AGT001 | 0 | 0 | 1 | 0 | 3 | 0 | N/A | N/A |
| AGT002 | 0 | 0 | 2 | 0 | 1 | 0 | N/A | N/A |
| AGT003 | 0 | 0 | 1 | 0 | 0 | 0 | N/A | N/A |
| AGT004 | 1 | 0 | 1 | 0 | 2 | 0 | 100.0% | 100.0% |
| AGT005 | 0 | 0 | 1 | 0 | 2 | 0 | N/A | N/A |
| AGT006 | 0 | 0 | 3 | 0 | 5 | 2 | N/A | N/A |
| AGT007 | 0 | 0 | 6 | 0 | 0 | 0 | N/A | N/A |
| AGT008 | 0 | 0 | 1 | 0 | 0 | 0 | N/A | N/A |
| AGT009 | 0 | 0 | 1 | 0 | 0 | 0 | N/A | N/A |

Of 33 observations across 15 selected repository scopes, 18 have supported binary labels. Two further supported registrations have no security classification. The remaining 13 are unsupported. Only one positive was reviewed, so the AGT004 rates describe that single example. N/A indicates a zero denominator. Eleven scopes completed, up from ten at the [frozen baseline](../evaluation/baseline-section-7.json). Four remain partial.

## Section 7 baseline

Two untimed runs of scanner commit `3f29e75` produced identical [results](../evaluation/baseline-section-7.json). The [review protocol](../evaluation/real_review.md) describes 15 pinned scopes, 26 files and 33 observations. Ten additional scopes were labelled before scanning. Ten scans completed and five reported partial coverage. The scanner supported 14 of 33 observations (42.4%). A successful exit can still omit framework-specific behaviour.

Among supported labels, AGT004 had the sole true positive. There were 12 true negatives, one AGT007 false positive and zero misses. Two further AGT007 alerts were outside the frozen labels. Only AGT004 has a positive example, so its measured precision and recall each rest on one positive. Other rules have no measured recall.

## Original five-scope review

Agentic Auditor scanned 15 pinned Python files across five public MIT-licensed repositories. Of 16 reviewed locations, nine negative controls produced no alerts, one positive destination-review candidate was missed, and six locations exercised unsupported behavior. No alerts fell outside the reviewed locations. The sample had one positive, which limits any inference about accuracy on other projects.

## Repository results

Each scan used the listed example directory as its root and included only the files in the manifest. Timings are from one Windows run with Python 3.13.7 and include scanner startup costs within the evaluation process, with the first scope paying the credential backend's initialization cost. The repository links point to the exact revisions and scope directories. [File manifest and digests](../evaluation/real_repositories.json)

| Repository and scope | Files | Scan seconds | Exit | Review observations |
| --- | ---: | ---: | ---: | --- |
| [LangChain MCP examples](https://github.com/langchain-ai/langchain/tree/aec2da59d76f20c20f295cbef4340d095f370dd2/libs/langchain_v1/examples/mcp) | 2 | 0.8721 | 2 | Unresolved runtime MCP tool list at `destructive_interrupt.py:59`. |
| [LangGraph monorepo example](https://github.com/langchain-ai/langgraph/tree/4748a0f968a89d49985f1a5fdada93897e687afe/libs/cli/uv-examples/monorepo) | 4 | 0.0488 | 0 | The `StateGraph` entry point and nested source roots are outside current coverage. |
| [Deep Agents research example](https://github.com/langchain-ai/deepagents/tree/6521ce86f44d140e1037f1f5eabad7efa6342ebf/examples/deep_research) | 5 | 0.2732 | 0 | Missed the search-result URL request. The factory and returning fetched content through a tool result are unsupported. |
| [OpenAI Agents SDK basic examples](https://github.com/openai/openai-agents-python/tree/459fa525129d34dbfebe025669888b609bea59de/examples/basic) | 2 | 0.0355 | 0 | The SDK's agent factory and tool registration are unsupported. |
| [Pydantic AI examples](https://github.com/pydantic/pydantic-ai/tree/ef2eafb989a6b5f310233bbbb016168c2d5af8a5/examples/pydantic_ai_examples) | 2 | 0.0567 | 0 | Pydantic AI tool decorators are unsupported. The reviewed SQL queries use bound parameters. |

In the baseline run, one scope emitted an incomplete-scan diagnostic and four returned exit 0. See the diagnostic recheck below for updated exit codes.

### Coverage diagnostic recheck

Re-running the same 15 files with SDK entry-point diagnostics returned exit 2 for all five scopes. The LangChain MCP diagnostic stayed at `destructive_interrupt.py:59`. New diagnostics point to LangGraph `graph.py:26`, Deep Agents `agent.py:54`, OpenAI `hello_world.py:7` and `:12` and `tools.py:26` and `:34`, and Pydantic AI `bank_support.py:54` and `pydantic_model.py:28`.

With search-result tracking, the pinned Deep Agents scan reports AGT004 at `research_agent/tools.py:31`. The trace starts at the Tavily search and passes through the helper that fetches the URL. The updated results contain one true positive, nine true negatives, six unsupported observations, zero false positives, and zero misses. All five scopes still report partial coverage.

## Per-rule results

The baseline confusion matrix includes the ten locations labelled positive or negative. Unsupported observations have a separate column. [Labels and review protocol](../evaluation/real_review.md)

| Rule | True positives | False positives | True negatives | Misses | Unsupported |
| --- | ---: | ---: | ---: | ---: | ---: |
| AGT001 | 0 | 0 | 1 | 0 | 0 |
| AGT002 | 0 | 0 | 2 | 0 | 1 |
| AGT003 | 0 | 0 | 1 | 0 | 0 |
| AGT004 | 0 | 0 | 1 | 1 | 0 |
| AGT005 | 0 | 0 | 1 | 0 | 1 |
| AGT006 | 0 | 0 | 1 | 0 | 4 |
| AGT007 | 0 | 0 | 2 | 0 | 0 |
| **Total** | **0** | **0** | **9** | **1** | **6** |

The AGT004 miss was a static review candidate. A registered search tool passes externally selected result URLs to an HTTP client. The candidate exercises framework recognition and indirect destination tracking. [Reviewed HTTP call](https://github.com/langchain-ai/deepagents/blob/6521ce86f44d140e1037f1f5eabad7efa6342ebf/examples/deep_research/research_agent/tools.py#L31)

Precision is undefined because the scanner emitted zero findings in these scopes. The six unsupported observations remain outside the accuracy totals. The repository source was inspected and scanned as text.

## Reproduce

```powershell
uv run --offline python -m evaluation.real --fetch
uv run --offline python -m evaluation.real --omit-timing
```

The first command downloads missing source files from the pinned public revisions and requires network access for that step. The evaluator verifies the exact file inventory, digests, and label anchors before calling the scanner. Repeated untimed runs produced identical counts, outcomes, and diagnostics. [Evaluator](../evaluation/real.py)


## Section 8 recheck

Two untimed runs at `2a383bd` with dataset digest `24cf5158a2e8ee678e60db2844285e565d6f467f92d6e7392c754b8cdb03ec1b` matched. Only the OpenAI scope changed. Both registrations and both Runner calls now have conformance coverage. The two literal prompts scored as true negatives. The registration observations remain outside accuracy calculations. Support rose from 14 to 18 of 33, with 11 complete and four partial scans. Only support fields changed in the frozen labels.


## Section 9 recheck

Two untimed runs of scanner `fcd9d21` matched byte for byte. The dataset SHA-256 is `005b1779ea44035538cba61183d2b3702790a8f57bec4f38043e64432e50f6d8`. All classifications, locations and source pins match section 7. Six support flags changed across sections 8 and 9.

| Measure | Section 7 | Section 9 |
| --- | ---: | ---: |
| Supported observations | 14/33 | 20/33 |
| Complete scopes | 10/15 | 11/15 |
| True positives | 1 | 1 |
| True negatives | 12 | 17 |
| False positives | 1 | 0 |
| Misses | 0 | 0 |
| Alerts outside reviewed labels | 2 | 0 |

The two newly supported MCP controls launch specific Python scripts. Both scored as true negatives. The tutorial placeholder at line 27 also scored as a true negative. Lines 67 and 98 produced no further alerts and remain outside the labelled set. Two supported OpenAI registration observations remain unadjudicated. The other 13 unsupported observations are excluded from accuracy calculations. The only labelled positive remains AGT004. AGT008 and AGT009 have synthetic positive tests and public negative controls.

## Historical tool positives

### Section 12 baseline

The [manifest](../evaluation/historical.json) was committed at `fe98e4f` before the first scan. These are implementation files from [LangChain Community 0.0.27](https://pypi.org/project/langchain-community/0.0.27/) and [CrewAI Tools 0.4.8](https://pypi.org/project/crewai-tools/0.4.8/). A positive labels an input-controlled operation for review. Exposure depends on deployment and registration. The LangChain HTTP selection was informed by a [published advisory](https://github.com/advisories/GHSA-h5gc-rm8j-5gpr). Treat this purposive sample separately from blind accuracy estimates.

| Source | Rule | Reviewed capability | Exact matches |
| --- | --- | --- | --- |
| LangChain ShellTool | AGT001 | Command passed to a process wrapper | 0/1 |
| LangChain QuerySQLDataBaseTool | AGT002 | Statement passed to a database wrapper | 0/1 |
| LangChain RequestsGetTool | AGT004 | Caller-selected GET destination | 0/1 |
| CrewAI ScrapeWebsiteTool | AGT004 | Caller-selected website | 0/1 |

Two offline runs returned zero findings and no diagnostics. All four positives are outside current registration coverage. None count as true negatives. The original 33 observations and their scores remain separate.

To reproduce, download each named wheel from PyPI, verify its SHA-256, and copy only the manifest entries into one empty directory per release, preserving paths. Verify each file digest and source anchor, then run `agent-auditor scan DIRECTORY` independently. Match rule, file and line. The packages need no installation or execution.

## Pydantic AI recheck

Two untimed runs at `933f43a` agreed. Both constructors and the bank tool decorator resolve. The remaining diagnostics are nested invocations at bank_support.py lines 93 and 99 and pydantic_model.py line 31. The dependency method path still lacks end-to-end evidence. The 33 original observations therefore retain their support flags, including 20 supported observations and 13 unsupported ones. Four scopes remain partial.


## Section 15 standalone recheck

Two untimed runs on scanner `db918b9` matched four of four frozen locations, up from zero in section 12. The matches comprise one AGT001, one AGT002 and two AGT004 observations. Ten additional LangChain locations (one command and nine HTTP operations) remain unreviewed and excluded from the score. This is targeted regression coverage. The scanner was developed with these cases visible. Agent ownership and runtime exposure remain unconfirmed.

Place the two pinned wheels in a local cache and run `python -m evaluation.historical --cache PATH`. The evaluator verifies the archive and file digests and source anchors before scanning temporary copies. It reports missed and unreviewed locations separately. The original public benchmark still covers 20 of 33 observations with four partial scopes.


## Section 16 recheck

Two untimed runs at `768fe3f` reproduced 21 supported observations and 12 complete scopes. Both Pydantic files completed without findings. The three nested call diagnostics from section 13 cleared. The registration observation now has supported status and remains unadjudicated. The bound SQL controls remained quiet.

## Section 17 graph recheck

The pinned graph has a finite route back to the model or to END. Two untimed evaluations agree on 13 complete scans of 15 and 22 supported observations of 33. The factory remains unadjudicated. The sample contains no labelled positive for graph ingress.

## Section 18 registration recheck

Two untimed runs agree on 23 of 33 supported observations and 13 of 15 complete scopes. The three newly supported observations since section 15 are unadjudicated registrations. The sole positive, AGT004, still matches. The Deep Agents loop-built search result and LangChain runtime tools remain partial. These samples cannot establish recall across rules.

## Section 19 patched controls

The [separate historical comparison](../evaluation/patched_review.md) freezes 17 labels before scoring. Both later revisions matched all ten supported labels (58.8% coverage). Seven observations remain unsupported and nine additional alerts are unreviewed. This purposive review overlaps previously studied tools and cannot establish general accuracy.

## Section 21 loop-built result recheck

Two untimed runs agreed. The Deep Agents scope now scans completely: the search tool's loop-built result is traced and no longer produces the partial diagnostic. Complete scopes rose from 13 to 14 of 15. Supported observations stay at 23 of 33, because `da-tool-result` is frozen as unsupported. The scope raised no new alerts and the labelled AGT004 positive still matches. The traced result reaches no risky tool on the same agent, so no AGT006 finding follows. The LangChain runtime MCP tool list remains the only partial scope.

A second change resolves `MCPAdapter(files_server())` in the LangChain scope through the static FastMCP factory in `_servers.py`. That scope now completes with status 0, so all 15 scopes complete. Supported observations stay at 23 because `lc-dynamic-mcp` is frozen as unsupported. The resolved `delete_file` tool is a stub, so no alert appears and the `lc-approval` negative still holds. Two untimed runs agreed.

## Section 22 registration diagnostics

The smolagents scope previously exited 0 even though its seven `@tool` functions and `CodeAgent` are outside the adapters. The frozen `smolagents-4-33` label already records that registration as unsupported. That scope now returns status 2 with eight `unsupported tool registration` diagnostics. Complete scopes went from 15 to 14 of 15. Supported observations, classifications and alerts are unchanged. This is a correction: the earlier clean status overstated coverage.

