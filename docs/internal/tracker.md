# Agentic Auditor implementation tracker

Work through the unchecked items in order. Items in each milestone are small enough to implement and verify individually. If an item grows, split it here before continuing. Insert new prerequisites above dependent tasks and record any change in priority. Run each item's checks before marking it complete or moving on. See the [implementation workflow](../rules.md#implementation-workflow). The [current plan](current_plan.md) records the next steps from the latest audit.

## Completed baseline

- [x] Implement offline scanning for Python, `.env`, and `mcp.json` with AGT001–007 and terminal and Markdown reports.
- [x] Add review-only fix previews for supported AGT001–005 cases and verify the bundled approval replay.
- [x] Export permission paths from AGT006 findings as Graphviz DOT.
- [x] Cover asynchronous shell calls, credentials assembled from literal fragments, and the reported access-token pattern.
- [x] Validate a fresh Windows installation and publish the sample report, graph, and walkthrough. The baseline passed 168 tests and matched 126 existing synthetic labels. [Release validation](../release-validation.md)

## 1. Async invocation and coverage gaps

- [x] Trace external content through `await agent.ainvoke(...)`. Verified equivalent findings and trace locations for sync and async support fixtures.
- [x] Resolve a simple assignment alias for a known agent. Verified that rebinding either name preserves the other name's binding and that two agents remain separate.
- [x] Report recognized unsupported invocation or registration with its file and line. Verified that partial scans return status 2 and preserve other findings.

## 2. Cross-file Python analysis

- [x] Index scanned local modules and their top-level functions. Verified package initializers, source roots, duplicate names, and cycles.
- [x] Resolve absolute and relative imports of registered tools, including aliases, qualified references, and package re-exports. Verified that ambiguous or unresolved tools produce partial-scan diagnostics.
- [x] Follow supported helper calls across local imports with a bounded analysis budget. Verified source, parameter, helper, and operation locations across modules.
- [x] Compare equivalent single-file and multi-file fixtures through the CLI. Verified matching rules and severities, file-specific evidence, and byte-identical repeated graph output.

## 3. Evaluation on real repository layouts

- [x] Select five public MIT-licensed Python agent repositories. Recorded immutable revisions, expected layouts, review scopes, and SHA-256 digests for all 15 selected files.
- [x] Label reviewed instances and expected paths. Verified 16 rule-and-location labels against pinned source bytes before scoring. Kept the public repository set separate from the synthetic development cases.
- [x] Run the scanner and publish per-rule false positives, misses, unsupported paths, incomplete scans, and scan times. Verified two identical untimed runs from the pinned files and labels. [Public repository evaluation](../public-repository-evaluation.md)

## 4. SARIF, CI, and release coverage

- [x] Export findings and source traces in SARIF with stable rule identifiers. Finding and partial-scan reports validate against the OASIS 2.1.0 schema throughout the tested cases.
- [x] Add severity thresholds and document their exit behavior. Verified clean, below-threshold, threshold, and incomplete scans through a wheel-installed CLI outside the checkout.
- [x] Add GitHub Actions integration and preserve report artifacts on finding and incomplete-scan exits. Verified the scan and gate steps locally on both exit paths.
- [x] Add clean-install and test jobs for Python 3.11–3.15 across Windows and Linux. Verified the built package and full test suite locally on Windows with Python 3.13.7.
- [x] Confirm the first hosted matrix run and inspect the scan artifact on GitHub Actions. All ten jobs passed and the uploaded archive contained valid SARIF 2.1.0 JSON and a Markdown report.

## 5. Additional sources and privileged operations

- [x] Add a LangChain `VectorStoreRetriever` source adapter. Verified sync and awaited async retrieval, joined document content, unused results, and separate agent bindings.
- [x] Trace PyGithub issue titles and bodies into the intended agent. Verified detection and unused-content and metadata controls.
- [x] Trace PyGithub pull request titles and bodies into the intended agent. Verified cross-file helper evidence, numeric metadata, and content routed to a separate agent without a risky tool.
- [x] Trace parsed email subject and body content. Verified used and unused content, unrelated headers, fixed literal messages, and cross-file traces.
- [x] Trace Streamlit uploaded-file content. Verified used and unused uploads, indexed uploads, helper decoding, and ordinary files.
- [x] Add static approval checks for `os.remove`, `os.unlink`, `os.rmdir`, and `shutil.rmtree`. Verified exact-target approval, missing approval, and approval for a different target or action.
- [x] Check approval on `os.replace`. Verified guarded and unguarded calls, swapped operands, and keyword binding.
- [x] Extend graph labels for recognized approval controls. Verified distinct data, capability, and approval edges and the guard source location.
- [x] Report known unsupported agent SDK entry points as coverage diagnostics. Verified LangGraph, Deep Agents, OpenAI Agents SDK, and Pydantic AI in the pinned scopes and clean controls for imports, local lookalikes, and supported LangChain use.
- [x] Trace external content returned by a supported tool separately from direct message input. Verified same-agent registration, unused responses, and distinct result and message traces.
- [x] Track Tavily result URLs to HTTP destinations in supported registered tools. Verified result loops and indexing, unrelated fields, and constrained destinations.
- [x] Verify the pinned Deep Agents destination case through its registered search tool and defaulted helper. Verified AGT004 at the labelled HTTP call with the SDK partial diagnostic retained.
- [x] Support explicitly configured nested package source roots. Verified shared-package resolution and relative re-exports, duplicate names, and invalid path handling through the scanner and CLI.
- [x] Push section 5 to `main` and verify the hosted test matrix and scan reports on `2e100b6`.

Execution order: 6 → 7 → (8 and 9, after the section 7 baseline) → 10 → 11.

## 6. Framework conformance fixtures

- [x] 6.1 Define a framework-neutral fixture spec for tool ownership, content ingress and partial status. Cases: two agents with different tool permissions; imported and aliased registrations; sync and async invocation; agent reassignment and tool-list mutation; external content routed to an unrelated agent. Check that each case states expected findings (rule, file, line), trace shape and scan status.
- [x] 6.2 Render the spec for LangChain. Check that every case passes with the original 290 tests and 126 synthetic labels unchanged.
- [x] 6.3 Add expected-partial cases for frameworks without an adapter, including unsupported registration that retains existing findings. Check that a case which exits 0 without a diagnostic fails the suite.
- [x] 6.4 Extract an adapter interface from `auditor/analysis.py` (agent registration, tool decorator, invocation) and migrate LangChain onto it. Verify identical terminal, Markdown, SARIF and DOT output before and after, and deterministic output across repeated scans.

## 7. Blind-labelled public repository expansion

Complete before sections 8 and 9 so their effect is measured against labels they did not shape.

- [x] 7.1 Separate positive, negative and unadjudicated classifications from supported and unsupported status. Preserve the ten classified observations and review the six coverage observations independently. Exclude unadjudicated and unsupported cases from accuracy metrics.
- [x] 7.2 Anchor OpenAI registration and invocation coverage at hello_world.py lines 7 and 12 and tools.py lines 26 and 34. Check support or explicit diagnostics at each location.
- [x] 7.3 Pin 10 to 15 additional permissively licensed Python agent example repositories by revision, scope and SHA-256 in evaluation/real_repositories.json. Include public MCP configurations where available.
- [x] 7.4 Label reviewed locations before running the scanner, in a separate commit from scanner results. Include AGT005 and AGT006 wherever suitable examples exist, with at least two real positives each for AGT001-004 and AGT007 where they exist. Verify unique labels and source anchors, with duplicate-label validation.
- [x] 7.5 Freeze labels, source pins and methodology in Git before scoring. Report missing positives as "none found" within the reviewed scope. Keep the original baseline for subsequent comparisons.
- [x] 7.6 Extend `evaluation/real.py` to report per-rule precision and recall, supported-observation percentage, complete versus partial scan percentage and unadjudicated findings, with undefined metrics shown as N/A.
- [x] 7.7 Save two identical untimed baseline runs with scanner commit and dataset digest. Preserve provenance for every subsequent benchmark.

## 8. OpenAI Agents SDK adapter

- [x] 8.1 Pin the SDK version and record supported registration and invocation forms in `docs/rules.md`.
- [x] 8.1a Check the pinned agents.decorators.tool form alongside function_tool. Require explicit diagnostics for any unsupported form.
- [x] 8.2 Recognize `@function_tool`, including imported and aliased decorators, and explicit tool ownership by agent. Check that section 6 ownership cases pass.
- [x] 8.3 Recognize `Runner.run` and `Runner.run_sync` as invocations. Check that external content reaches privileged tools and that multiple agents keep isolated permissions.
- [x] 8.4 Preserve cross-file evidence through imported tools and helpers. Verify matching rules and traces across single-file and multi-file fixtures.
- [x] 8.5 Keep partial diagnostics for handoffs, streaming and dynamic tool lists. Verify status 2 with existing findings retained.
- [x] 8.6 Confirm the adapter does not import or run the target SDK. Verify by scanning with the SDK uninstalled.
- [x] 8.7 Re-run the public evaluation. Verify against the section 7 baseline that unsupported locations become correctly labelled supported ones rather than going silent, and that the original 290 tests and 126 labels still pass.

## 9. MCP configuration rules

- [x] 9.1 Add AGT008 (critical): MCP server exposing unrestricted shell execution. Distinguish a configured shell launcher from an exposed shell capability. Document that detection relies on recognized server commands and arguments.
- [x] 9.2 Add AGT009 (high): MCP server exposing unrestricted filesystem access. Recognize restricted roots and handle Windows and Unix paths.
- [x] 9.3 Extend AGT007 to credentials in server `env` and `args`, separating environment references from embedded values. Verify no duplicate finding for the same line.
- [x] 9.3a Reproduce the tutorial placeholder false positive with synthetic controls. Verify real-looking synthetic values remain detected and compare the three alerts with the frozen baseline.
- [x] 9.4 Report malformed JSON as an explicit diagnostic with partial status.
- [x] 9.5 Check that no credential value appears in terminal, Markdown, SARIF or DOT output.
- [x] 9.6 Update the hardcoded AGT001-007 coverage text in `auditor/report.py`, the CLI reporting, `docs/rules.md` and SARIF rule metadata.
- [x] 9.7 Add positive, negative and ambiguous fixtures. Extend evaluation and SARIF tests for AGT008 and AGT009, validate OASIS 2.1.0 and compare with baseline allowing documented AGT007 changes.

## 10. Remediation verification

Already covered by `tests/test_fix_previews.py` and `tests/test_replay.py`: patch application, syntax validity, clean rescan for AGT001-004, original source untouched, manual guidance for uncertain changes, credential suppression, blocked unauthorized sends, exact approval, and approval reuse.

- [x] 10.1 Add behaviour-preservation checks for AGT001-004: the patched tool still performs its legitimate operation on an approved input.
- [x] 10.2 Define AGT005 success as resolution of the targeted finding with legitimate sends preserved and the expected residual findings (the guarded demo keeps AGT006 medium and AGT007). Verify on the demo.
- [x] 10.3 Record per-rule rates in docs/evaluation.md. Divide previews by reviewed findings, applied patches by previews, targeted resolutions by applied patches and behaviour checks passed by checks attempted. Use N/A for empty denominators.

## 11. Release validation and benchmark publication

- [x] 11.1 Run the full regression suite and the 126 synthetic labels.
- [x] 11.2 Re-run the expanded public evaluation and compare with the section 7 baseline.
- [x] 11.3 Publish per-rule detection and remediation metrics.
- [x] 11.4 Verify clean installation across the supported Python versions and the hosted GitHub Actions workflows.
- [x] 11.5 Validate the uploaded SARIF and Markdown artifacts.
- [x] 11.6 Update the README, rule catalogue, architecture notes and pitch material with verified results only.

## 12. Historical agent tool positives

- [x] 12.1 Pin public historical distributions and commit source labels before scanning. Keep advisory-informed cases separate.
- [x] 12.2 Check file and archive digests and report matched locations separately from unsupported tool classes.

## 13. Pydantic AI

- [x] 13.1 Bind instance decorators and trace sync and async calls. Check ownership, injected context and partial cases.
- [x] 13.2 Recheck pinned Pydantic examples and record remaining limits.

## 14. Live replay

- [x] 14.1 Capture a local model draft and replay it with an in-memory outbox. Verify approval counts.
- [x] 14.2 Render and verify a short clip from the recorded run.

## 15. Standalone tool-class analysis

- [x] 15.1 Recognize imported LangChain and CrewAI BaseTool classes, aliases and local subclasses. Reject shadowed names and unrelated classes.
- [x] 15.2 Inspect _run and _arun parameters using existing operation rules. Distinguish standalone evidence from agent registration and exclude instance state.
- [x] 15.3 Follow bounded instance helper calls and recognized framework wrappers. Verify operand selection and source lines.
- [x] 15.4 Exercise positive and negative CLI, Markdown, SARIF and graph cases. Verify stable output and document limits.
- [x] 15.5 Rescore the four frozen historical cases twice. Record additional findings separately and recheck existing benchmarks.
- [x] 15.6 Push completed changes and verify hosted installations, tests, scan gate and uploaded reports.

## 16. Pydantic AI coverage

- [x] 16.1 Trace direct calls under main guards. Check both pinned examples.
- [x] 16.2 Handle nested branches and context managers. Verify branch-local ownership and partial diagnostics.
- [x] 16.3 Resolve dependency methods. Test parameter binding and bound SQL controls.
- [x] 16.4 Propagate tool results across instance tools. Check isolation between agents.
- [x] 16.5 Compare both pinned scopes against the section 13 diagnostics.

## 17. LangGraph support

- [x] 17.1 Recognize StateGraph construction and aliases with lookalike controls.
- [x] 17.2 Index node and tool registrations. Verify graph ownership.
- [x] 17.3 Follow edges and state updates with bounded traversal. Test cycles.
- [x] 17.4 Trace external content across nodes and check unrelated paths.
- [x] 17.5 Export graph evidence and verify deterministic DOT.
- [x] 17.6 Retain findings on unresolved dynamic graphs and verify partial status.

## 18. Deep Agents and MCP expansion

- [x] 18.1 Track subagent tool ownership with sibling isolation tests.
- [x] 18.2 Trace delegation and returned content with source locations.
- [x] 18.3 Resolve static MCP registrations and verify runtime-only diagnostics.
- [x] 18.4 Extend MCP configuration patterns with restricted and ambiguous controls.
- [x] 18.5 Align CLI and Markdown coverage with the supported framework subset.
- [x] 18.6 Verify the pushed matrix and inspect the hosted report archive.

## 19. Independent benchmarking

- [x] 19.1 Select published, patched historical cases. Verify revisions, licenses and hashes.
- [x] 19.2 Add positive and negative observations per rule where available.
- [x] 19.3 Commit labels before scoring and identify advisory-informed selections.
- [x] 19.4 Compare coverage and supported accuracy separately across frozen revisions.
- [x] 19.5 Publish reproducible per-rule results after matching two untimed runs.

## Review of b7f7e5f

- [x] R0 Track unpacking, loops, comprehensions, mutations and unsupported targets.
- [x] R1 Resolve sends and verify approval trust.
- [x] R2 Cover missing operations with operand controls.
- [x] R3 Expose exclusions and secret suppressions.
- [x] R0b Cover unpacked helper returns and flag unresolved match bindings.
- [x] R4 Verify held-out cases and refresh the README.

## Audit follow-up (2026-12-27)

Inserted before section 20. Details, checks and excluded changes are in the [current plan](current_plan.md#2-bring-over-the-useful-parts-of-review-improvements). Each item must leave all four evaluation outputs identical to `main` or document the gain.

- [x] A1 Keep the uncommitted AGT007 line filter out of `main`. Commented keys, 40-hex tokens and keys beside `data:image` must stay detected. The filter is saved in a named stash. Eight new cases in tests/test_rule_integration.py pass on HEAD, six fail with the filter applied, and all 486 tests pass.
- [x] A2 Interpret `node -e` and `--eval` as evaluated code for AGT001. Added exact, case-sensitive `-e`, `--eval`, `-p` and `--print` flags for `node` and `nodejs`. Three positive and three negative cases in tests/test_tool_rules.py and all 492 tests pass. All four evaluation outputs are identical to `main`.
- [x] A3 Treat `Path.unlink()` as a file write. Keep `os.unlink` bound to its path for AGT005. Two positive and two negative cases plus an `os.unlink` control in tests/test_tool_rules.py and all 497 tests pass. All four evaluation outputs are identical to `main`.
- [x] A4 Recognize `os.rename`, `os.makedirs` and `os.spawn*` operands. Added `os.mkdir` with the same binding. Six positive cases with fixed-value controls in tests/test_review.py, three negative cases in tests/test_tool_rules.py and all 506 tests pass. All four evaluation outputs are identical to `main`.
- [x] A5 Treat unsafe `yaml.load` forms as deserialization and exclude safe loaders. A separate AGT001 risk keeps pickle output unchanged. `full_load` and `FullLoader` count as unsafe. Fifteen cases in tests/test_tool_rules.py, including aliases and a local `SafeLoader` lookalike, and all 521 tests pass. All four evaluation outputs are identical to `main`.
- [x] A6 Trace `urllib.request.urlopen` content and BeautifulSoup input as external sources. Covers direct calls, assigned responses and `with` blocks at top level and in helpers, plus `.read()`, `.decode()` and `get_text()`. `urlretrieve` is excluded because it returns a filename. Seven positive and four negative cases in tests/test_review.py and all 532 tests pass. All four evaluation outputs are identical to `main`.
- [x] A7 Read `.mcp.json` and `claude_desktop_config.json` as MCP configurations. One shared name set in auditor/walker.py drives file selection and the MCP check. Findings, malformed-JSON diagnostics and a skipped lookalike name in tests/test_mcp.py and all 537 tests pass. All four evaluation outputs are identical to `main`.
- [x] A8 Scan `.yml`, `.yaml` and `.envrc` files for credentials and update the README file list. YAML files run only the credential check. Five cases including environment references and CI secret expressions, a skipped backup name in tests/test_rule_integration.py and all 543 tests pass. All four evaluation outputs are identical to `main`. Found that unquoted `.env` values are missed (A9).
- [x] A9 Report unquoted `KEY=value` and `export KEY=value` credentials in `.env`, `.env.*` and `.envrc`. Keep references, empty values, placeholders and allowlist pragmas quiet. Thirty-seven cases in tests/test_rule_integration.py and all 580 tests pass. Evaluation outputs are identical to `main`, but the pinned sources contain no dotenv files. [Resolved issue](bugs.md#unquoted-env-values-were-not-reported)

## 20. Product polish and release

- [x] Add interactive permission graph navigation and verify trace locations. `--graph-html` writes an offline page built from the same graph as DOT. Each node links to its file and line. DOT output is byte-identical on 19 inputs, including every pinned repository. Headless Edge confirmed selection, path highlighting, keyboard Enter and no horizontal overflow at 1400 and 390 px. Seven tests in tests/test_graph_html.py and all 587 tests pass.
- [x] Record a model-selected tool call using the isolated demo outbox. demo/tool_choice.py lets SmolLM2-135M choose between `send_email`, `add_internal_note` and no call under schema-constrained greedy decoding, from the agent's own message. It chose `send_email` with recipient `John Doe`. The replay gave outbox counts 1, 0, 1 and 0 as in section 14. Two runs were byte-identical. Five tests in tests/test_tool_choice.py and all 592 tests pass.
- [x] Refresh pitch materials against the verified benchmark. Slide 7 now reads 592 tests, 123 of 126 synthetic labels and 23 of 33 public observations with two partial scans. Slide 6 lists the five supported frameworks and slide 5 cites the model-selected replay. The hosted CI figure is rechecked in the push item.
- [x] Push release commits and verify the hosted matrix and artifacts. Pushed `e631437`. All ten matrix jobs and the scan workflow passed. The downloaded archive matched its digest and its SARIF and Markdown validated. [Release 0.1.0](../release-validation.md#release-010)
- [x] Prepare versioned release notes and validate the built package. [Release notes](../release-notes.md) for 0.1.0. The wheel installed cleanly outside the checkout and passed the installed-CLI check.

## 21. Open issues after release

- [x] 21.1 Resolve `self.` methods through visible base classes. Stop at the first unresolved base. Record the pinned inherited observations without changing the frozen protocol. Nine cases in tests/test_standalone.py and all 601 tests pass. All four evaluation outputs are identical.
- [x] 21.2a Trace loop-built tool results. Model assignment-only loops, list mutations, try blocks whose branches all return, `chr(n)` join separators and the markdownify and html2text converters. The pinned Deep Agents scope now completes. Eleven cases in tests/test_tool_results.py and all 613 tests pass.
- [x] 21.2b Runtime MCP tool lists in the LangChain scope. Resolve `MCPAdapter` over a static local FastMCP factory, and keep a diagnostic for any other shape. Six cases in tests/test_mcp.py and all 619 tests pass. All 15 public scopes now complete.
- [x] 21.3 Decide how to label the AGT005 low-severity approval notices. Maintainer decision (2026-12-29): keep the frozen labels and report 123 of 126, with the three notices documented as intended.

## 22. Silent passes from the post-release audit

From the 2026-12-29 weakness audit, re-verified with isolated probe agents on 0.1.1. Each confirmed gap returned `Complete` and exit 0. Order: turn silent passes into diagnostics first, then add coverage. Each item needs the probe as a positive test and a lookalike negative control. All four evaluation outputs must stay identical or the change must be documented.

Review corrections: aiohttp `ClientSession` context-manager requests are already reported (AGT004), so they need no work. `pickle.Unpickler(open(arg))` is reported as AGT003 only. A warning for every skipped directory that contains `.py` files would make nearly every scan partial because `.venv` and caches are skipped, so 22.3 limits it to code-like skips.

- [x] 22.1 Report recognized but unsupported registration as a partial diagnostic: LangGraph `create_react_agent`, `bind_tools`, `StructuredTool.from_function`, CrewAI and smolagents `@tool`, smolagents `CodeAgent`, LlamaIndex `FunctionTool.from_defaults` and AutoGen `register_function`. Reuse the SDK entry point mechanism from BUG-007. Done: 17 call symbols, 3 decorator symbols and `.bind_tools`. Fifteen tests in tests/test_unsupported_registration.py pass, including local-module lookalikes. The smolagents public scope is now honestly partial. The dispatch-dict probe has no recognizable framework marker and moves to 22.2's unregistered-tool check where it applies.
- [x] 22.2 Warn "tool defined, registration not recognized" for an `@tool` function that no recognized registration uses, matching the standalone `BaseTool` treatment. Check a registered control stays complete. Done as standalone analysis instead of a bare warning: unregistered decorated tools are inspected and reported as `Unregistered tool` with registration unconfirmed. This matches standalone `BaseTool`. Seven updated tests (conformance `mutated` and `no-tools`, OpenAI ownership, and `tools=[]` path matching) and five new cases pass. All 639 tests pass.
- [x] 22.3 Scan `.pyw` files and the code cells of `.ipynb` notebooks. Give `build/` and `dist/` skips containing Python files a partial diagnostic. Keep environment and cache directories silent. Done. auditor/notebook.py extracts nbformat 4 code cells; notebooks are not importable and invalid ones are partial. Notebook code cells also get the Python credential checks, which covers the notebook part of 22.11. `build` and `dist` with Python inside give a diagnostic naming `--include-dir`, and environment and cache directories stay silent. One updated test (`test_skipped_paths_and_override`) and seventeen new cases pass, 655 passed in total.
- [x] 22.4 Merge `for` and `while` paths in operation analysis so a value tainted late in the body reaches earlier operations (`auditor/detectors/operations.py`). Done with a bounded fixpoint: silent passes discard matches, approvals, returns, warnings and budget until the state settles, then one recording pass runs. The loop target is rebound each pass, which keeps the Tavily search-result marker that a first draft lost. Depth above four or more than eight passes gives a diagnostic. Twelve cases in tests/test_loop_flow.py and all 667 tests pass.
- [x] 22.5 Merge `try`, `except`, `else` and `finally` assignments conservatively, as branches are. Done. `visit_Try` and `visit_TryStar` join the prefix states for handlers and join the outcomes afterwards. Nine cases in tests/test_loop_flow.py and all 676 tests pass.
- [ ] 22.6 Follow nested functions, lambdas bound to names, methods of local classes and `getattr(module, "literal")`. Give module globals written by a tool a partial diagnostic.
- [ ] 22.7 Add AGT001 sinks: `asyncio.create_subprocess_exec`, `os.exec*`, `os.posix_spawn*`, `runpy.run_path`/`run_module`, `importlib.import_module`, `__import__`, `pickle.Unpickler`, `torch.load` without `weights_only=True`, and model-controlled `env` in subprocess calls.
- [ ] 22.8 Add AGT004 sinks: `urllib3` requests, `socket.create_connection`, Playwright `page.goto` and Selenium `driver.get`.
- [ ] 22.9 Add AGT003 sinks: archive `extractall` targets and members, `shutil.move`, `os.chmod`, `aiofiles.open` and subprocess `cwd`.
- [ ] 22.10 Add AGT002 for `pandas.read_sql`, `read_sql_query` and SQLAlchemy `text()` built from input.
- [ ] 22.11 Read credentials from `.json`, `.toml`, `.ini` and notebook cells. Read Windsurf `mcp_config.json`.
- [ ] 22.12 Extend MCP rules: home and user directory roots for AGT009, Docker bind mounts of `/` or a drive root, and other recognized shell servers with wildcard command lists for AGT008.
- [ ] 22.13 Pass `--strict-secrets` in this repository's own scan workflow.
- [ ] 22.14 Scanner hardening: open files with no-follow semantics, or re-check after open to close the `lstat`/open race. Skip files with more than one hard link. Add a total file-count limit with a diagnostic. Replace the private detect-secrets `_process_line_based_plugins` call, or pin and test it explicitly.

## Deferred decisions

Review these items after the core milestones or when the user prioritizes one. If an item is selected, split it into separately testable checklist items first.

Sections 8 and 9 delivered the OpenAI adapter and static MCP configuration checks.
- [ ] Assess TypeScript and browser extension scope separately.
- [ ] Decide whether optional LLM-assisted fix suggestions or additional fixture-only verification belong in a later release.

## Verification log

- 22.5 Try statements. The audit probe reports AGT001. All four evaluation outputs are identical to 22.3. 676 tests passed.

- 22.4 Loops. Both audit probes report AGT001. A first draft merged the loop target between passes and lost the search-result marker, so the pinned deepagents AGT004 became FN. Rebinding the target each pass restored it. Final outputs of all four evaluations are identical to 22.3. 667 tests passed.

- 22.3 Skipped code. The `build`, `dist`, `.ipynb` and `.pyw` audit probes now give status 2, 2, 1 and 1. `--include-dir build` reports the tool. All four evaluation outputs are unchanged from 22.2: no pinned scope has build output or notebooks.

- 22.2 Unregistered tools. The audit probe now reports AGT001. A cross-file registered tool is reported once as registered. All four evaluation outputs are unchanged from 22.1: the pinned scopes have no unregistered risky tools. 639 tests passed.

- 22.1 Unsupported registration. All seven audit probes exit 2 with a named diagnostic, and the `create_agent` control still reports AGT001. `evaluation.real --omit-timing` moved smolagents from status 0 to 2 (15 to 14 complete) with no change to supported observations or alerts. `evaluation.run all`, `evaluation.patched` and `evaluation.historical` were unchanged. 634 tests passed.

- 21.2b MCPAdapter. `evaluation.real --omit-timing` moved the langchain scope from status 2 to 0. Complete scopes went from 14 to 15, supported observations stayed at 23 and no unadjudicated alerts appeared. `evaluation.run all`, `evaluation.patched` and `evaluation.historical` were unchanged. A probe with `os.remove` in the server tool reported AGT005 once and linked AGT006 from fetched page text. 619 tests passed.

- 21.2a Loop-built results. `evaluation.real --omit-timing` moved deepagents from status 2 to 1 with no diagnostics. Complete scopes went from 13 to 14 and supported observations stayed at 23. No unadjudicated alerts appeared and the result was identical across two runs. `evaluation.run all`, `evaluation.patched` and `evaluation.historical` were unchanged. 613 tests passed.

- 21.1 Inherited resolvers. The current scanner reported read.py:39 (medium) and write.py:45 (high) and nothing at file_search.py:38 in the materialized patched scopes. A same-module base returning a fixed path cleared, a base joining the input kept the finding, and an unresolved base listed first kept the conservative result. The real langchain utils.py placed beside the tool kept the finding. 601 tests passed. `evaluation.run all`, `evaluation.real --omit-timing`, `evaluation.patched` and `evaluation.historical` matched the pre-change outputs apart from the scanner commit.

- 20.5 Release notes and package. Built wheel and sdist with uv, inspected the 31 wheel entries, installed into a fresh Python 3.13 venv and ran `tests/check_installed_cli.py` with `-I` from outside the checkout. The installed CLI's SARIF passed OASIS 2.1.0 validation.

- 20.4 Push. Runs 52353705590 (ten jobs) and 52353705561 (scan) succeeded on e631437. Artifact 18073323859 was downloaded with the maintainer's stored credential, matched digest 3e9a247f…, and contained `findings.md` and `findings.sarif`. The SARIF was schema-valid with nine rules and zero results.

- 20.3 Pitch deck. Re-ran `evaluation.run all` (123 of 126 across the 28, 42 and 56 splits), `evaluation.real --omit-timing` (23 of 33, 13 complete and 2 partial), `evaluation.patched` (10 of 17 supported, all correct) and `evaluation.historical` (4 of 4) at 4a82db2. Replaced five text runs with python-pptx, kept formatting, and checked all eight slides in a LibreOffice PDF render. The package passed a zip integrity check.

- 20.2 Model-selected call. The weights digest matched demo/live-record.json and the interpreter used PyTorch 2.9.0 and Transformers 5.16.1. Decision scores were 32.75 against 30.125 for calling over no call, and 33.5 against 32.0 for `send` over `add`. The free-form function-calling prompt alone produced copied placeholders, so constrained decoding was required. 592 tests passed.

- 20.1 Graph page. Every node link resolved to its traced file and line in the demo and the combined demo scan, with a `file:` URI fallback across drives. A DevTools protocol check in headless Edge clicked n2 in the two-path demo: it selected n2 and its row, dimmed the five unrelated nodes and four edges, linked guarded/support.py:19 and stayed on the page. 587 tests passed.

- R4 Review complete with 478 tests, 123 of 126 original labels and three hash-verified tutorial controls. Two controls returned partial diagnostics. The exact tuple probe reports AGT001 on line 9.

- R0b Preserve content through helper unpacking and flag unsupported match captures. 30 focused and 478 total tests passed.

- R3 Expose skipped paths, directory overrides, strict secret checks and environment variants. 28 focused and 476 total tests passed.

- R2 Check combined shell flags, exec paths, pickle inputs, aiohttp and file copies. 26 focused and 474 total tests passed.

- R1 Resolve SMTP and messaging sends, HTTP bodies and explicit approval policy. 20 focused and 468 total tests passed.

- R0 Propagate inputs through unpacking, loops, comprehensions and mutations. 14 focused and 462 total tests passed.

- 19.5 Two untimed evaluation.patched runs matched byte for byte. Sections 15 and 18 each matched 10 of 10 supported labels with 7 unsupported and 9 extra alerts.

- 19.4 Compare frozen scanner revisions with separate coverage and supported accuracy. 3 focused and 448 total tests passed.

- 19.3 Verified the frozen label and manifest digests, three Git revisions and the advisory-informed support criteria before any scoring.

- 19.2 Verified 17 unique operation labels against all eight hash-pinned files. AGT006 through AGT009 have no matching review cases.

- 19.1 Verified two patched PyPI wheel hashes, MIT metadata and eight source digests against evaluation/patched.json.

- 18.6 On bcff527 all ten [Windows and Ubuntu jobs](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50978388765) passed on Python 3.11 through 3.15. The [scan archive](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50978388918/artifacts/17513528550) matched SHA-256 `91ec0064e61d975dbfd0d47eefdebe08455d9f984880d5819d6e929c5a3fcc42`. Markdown confirmed 23 files scanned. SARIF passed schema validation with nine rules. Both reports showed zero findings.

- 18.5 Update framework coverage in CLI, Markdown and README. 15 focused and 445 total tests passed.

- 18.4 Recognize explicit npm exec and uv tool launches with restricted controls. 50 focused and 444 total tests passed.

- 18.3 Inspect static FastMCP tools and flag runtime discovery. 42 focused and 436 total tests passed.

- 18.2 Trace potential delegation and cross-file child results to parent tools. 42 focused and 432 total tests passed.

- 18.1 Isolate named Deep Agents subagents and diagnose loop-based results. 40 focused and 430 total tests passed.

- 17.6 Resolve finite graph routes and diagnose incomplete execution paths. 17 focused and 428 total tests passed.

- 17.5 Export graph node locations in deterministic DOT and SARIF. 9 focused and 420 total tests passed.

- 17.4 Link external graph state to reachable compiled ToolNodes. 8 focused and 419 total tests passed.

- 17.3 Traverse explicit edges and per-key graph state with cycle and budget limits. 5 focused and 416 total tests passed.

- 17.2 Index named graph nodes and ToolNode capabilities per builder. 4 focused and 415 total tests passed.

- 17.1 Recognize imported StateGraph constructors and builder aliases. 45 focused and 413 total tests passed.

- 16.5 Two pinned runs matched. Both Pydantic files completed and supported observations rose to 21 of 33.

- 16.4 Link distinct tool results only within the owning agent in either registration order. 46 focused and 412 total tests passed.

- 16.3 Resolve local dependency methods with keyword binding and bound SQL controls. 15 focused and 408 total tests passed.

- 16.2 Isolate branch ownership and follow context-managed calls. 37 focused and 405 total tests passed.

- 16.1 Trace direct Pydantic calls under Python main guards. 10 focused and 403 total tests passed.

- 15.6 Section 15 is complete. At f2e5a7a all ten hosted wheel builds, installs, test suites and CLI checks passed. Scan and gate passed. Archive 17511549572 matched its digest and contained valid nine-rule SARIF and Markdown.

- 15.5 Verified all four historical locations twice, with ten unreviewed extras. All 401 tests and 126 synthetic labels passed. The separate public set retained 20 of 33 supported observations.

- 15.4 Twenty-one focused checks and all 401 tests passed. Repeated CLI, Markdown, SARIF and DOT output matched. Standalone reports had no permission edges or patch previews.

- 15.3 Nineteen focused checks and 399 tests passed. Wrapper operands, keyword binding, fixed arguments, recursion limits and helper trace locations were verified.

- 15.2 Fourteen focused checks and all 394 tests passed. Standalone findings retain definition and operand locations, omit previews and mark registration unconfirmed.

- 15.1 Six focused binding checks and all 386 tests passed for imports, aliases, subclasses and lookalikes.

- 14.2 Verified all 696 frames of the 29-second 1280x720 replay and inspected each scene. SmolLM2 wrote the draft. The harness proposed delivery.

- 14.1 One complete SmolLM2 draft was replayed with outbox counts 1, 0, 1 and 0. All 380 tests and 126 synthetic labels passed. The harness controls tool selection.

- 13.2 Two public evaluations agreed. Nested calls and dependency methods keep Pydantic partial. Support remains 20 of 33.

- 13.1 Pydantic instance ownership and direct calls passed 52 focused checks, 380 tests and 126 synthetic labels.

- 12.2 Both offline runs matched zero of four historical positives. Standalone tool classes lack recognized registration.

- 12.1 Verified four historical tool labels against two wheel digests before scoring. The LangChain HTTP case was selected using an advisory.

- Sections 10 and 11 rechecked at `aa0e2e0`. All 29 focused checks, 373 full-suite tests and 126 synthetic labels passed. Recounted six previews across 28 findings. Two untimed evaluations reproduced the published snapshot apart from the scanner revision. The eight-slide pitch package passed its integrity check.
- [Hosted matrix](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50228612771) passed all ten wheel builds, installs, test runs and isolated CLI checks. The [scan](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50228612551) passed its upload and exit gate. [Archive 17196758011](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50228612551/artifacts/17196758011) matched SHA-256 `321be3fc29bae5bb9b30729dac9d773d1ab0e028d28d6a683870c5e2d522c944`. OASIS SARIF 2.1.0 validation passed with nine rules. Both reports recorded zero findings in 22 scanner files.

- 11.6 Checked all nine rule headings, local documentation links and public counts against the release snapshot. The eight-slide PowerPoint passed package, import and layout checks. The README links the release deck and architecture notes.

- 11.5 Verified archive 17196411943 against its SHA-256, checked SARIF against OASIS 2.1.0 with nine descriptors, and confirmed Markdown reported 22 scanned files and zero findings.

- 11.4 GitHub Actions at f83fccc passed all ten clean wheel builds, installations, pytest and installed CLI checks on Windows and Ubuntu with Python 3.11–3.15 (run 50228015820). Scan, upload and exit gate passed in run 50228015767.

- 11.3 Published all nine detection rows and linked remediation rates. Verified the 33 observations reconcile with the release snapshot.

- 11.2 Two untimed runs at edef4d4 matched. The release snapshot supports 20 of 33 observations versus 14 at baseline. Only OpenAI, samples and smolagents changed. All classifications matched the frozen review.

- 11.1 Release run at 46f1a22 passed 373 tests and matched all 126 synthetic labels across the 28, 42 and 56 case splits.

- 10.3 Recounted 28 initial findings on 21 inputs. Six previews applied, cleared their targets and passed all six approved-input scenarios. Per-rule denominators match the fixture recount.

- 10.2 Eight patch and replay tests passed. Demo deliveries were 1, 0 and 1. AGT005 cleared and the guarded scan retained medium AGT006 and high AGT007.

- 10.1 Verify approved inputs for five reviewed AGT001 through AGT004 patches. Focused checks passed and the full suite recorded 373 passed.

- 9.7 All 52 focused tests, 373 total tests and 126 synthetic labels passed. OASIS SARIF 2.1.0 validated findings, clean and partial reports. Two identical untimed runs covered 20 of 33 public observations.

- 9.6 Publish nine-rule coverage in CLI help, reports and SARIF metadata. Focused checks passed and the full suite recorded 367 passed.

- 9.5 Check MCP redaction across CLI, Markdown, SARIF and permission graphs. Focused checks passed and the full suite recorded 367 passed.

- 9.4 Report malformed and ambiguous MCP JSON as partial scans. Focused checks passed and the full suite recorded 365 passed.

- 9.3a Exclude exact Python tutorial placeholders while retaining other credentials. Focused checks passed and the full suite recorded 361 passed with 126 synthetic matches.

- 9.3 Detect embedded MCP credentials and deduplicate AGT007 by line. Focused checks passed and the full suite recorded 357 passed.

- 9.2 Flag MCP filesystem volume roots across Windows and Unix. Focused checks passed and the full suite recorded 349 passed.

- 9.1 Detect explicit broad shell permissions in MCP server configurations. Focused checks passed and the full suite recorded 337 passed.

- 8.7 Verify four OpenAI anchors and 18 supported public observations. Focused checks passed and the full suite recorded 330 passed with 126 synthetic matches.

- 8.6 Verify offline OpenAI analysis with the SDK absent and imports blocked. Focused checks passed and the full suite recorded 330 passed.

- 8.5 Preserve existing findings on partial OpenAI handoffs, streams and dynamic tools. Focused checks passed and the full suite recorded 329 passed.

- 8.4 Verify equivalent OpenAI evidence through imported tools and helpers. Focused checks passed and the full suite recorded 324 passed.

- 8.3 Trace OpenAI Runner input through the shared framework contracts. Focused checks passed and the full suite recorded 323 passed.

- 8.2 Bind explicit OpenAI tool lists to their owning agents. Focused checks passed and the full suite recorded 317 passed.

- 8.1a Recognize pinned and aliased OpenAI tool decorators. Focused checks passed and the full suite recorded 315 passed.

- 8.1 Pinned the source syntax contract to openai-agents 0.4.2 and checked both Runner signatures and decorator forms.

- 7.7 Two untimed runs at 3f29e75 matched byte for byte. The frozen baseline covers 33 observations across 15 scopes.

- 7.6 Nine evaluation tests and all 310 tests passed. Accuracy excludes unsupported and unadjudicated cases. Reports include scan rates, review digests and Git provenance.

- 7.5 Checked the frozen inventory and confirmed AGT004 is the only rule with a labelled positive. Labels are pinned at 9a2daab.

- 7.4 Verified 33 unique anchored observations across 26 files. Seven evaluation tests and all 308 tests passed. Reserved AGT008 and AGT009 for unsupported MCP controls.

- 7.3 Verified digests for 11 new files from ten MIT or Apache-2.0 repositories, including one MCP configuration. The existing five evaluation tests and all 306 tests passed without scanning the added scopes.

- 7.2 Verified both pinned OpenAI digests and four AGT006 anchors, including two literal-input negative controls. Five evaluation tests passed.

- 7.1 All 306 tests passed. Preserved one positive and nine negatives. The other six sites describe coverage gaps without enough evidence for binary labels.

- 6.4 LangChain adapter passed 305 tests and 126 labels. Two post-change runs matched all four pre-change formats for nine inputs (SHA-256 7cfe347f4f03…). Explicit tool lists still accept undecorated functions.

- 6.3 Four unsupported SDKs retained AGT003 and returned status 2. Silent success failed the contract as intended. All 302 tests passed.

- 6.2 LangChain passed all six scenarios, 297 tests and 126 synthetic labels.

- 6.1 Six framework-neutral scenarios passed the contract check and all 291 tests passed.

- Section 5 hosted verification on `2e100b6`. GitHub Actions reported ten successful Ubuntu and Windows jobs for Python 3.11–3.15, each with a wheel build, wheel install, pytest run, and installed CLI smoke test. The scan, report upload, and exit gate passed. The downloaded archive matched the SHA-256 digest in GitHub's artifact metadata and contained `findings.sarif` and `findings.md`. SARIF 2.1.0 listed AGT001–007 with a successful invocation and no results. The Markdown report recorded a complete scan of 20 files and zero findings. [Test matrix](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531687) · [Scan run](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531513) · [Report archive](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531513/artifacts/17158094884)

- Nested source roots. `uv run --offline python -m pytest -q tests/test_project.py tests/test_cross_file.py tests/test_real_evaluation.py` passed all 25 cases. The full suite passed 290 tests and `uv run --offline python -m evaluation.run` matched all 126 synthetic labels.

- Pinned search destination. The focused run across search destinations, pinned evaluation, and agent invocations passed all 39 cases. The full suite passed 285 tests. `python -m evaluation.real --omit-timing` reported one true positive, nine true negatives, six unsupported observations, zero misses, and zero false positives across the five partial scans.

- Search destinations. `uv run --offline python -m pytest -q tests/test_search_destinations.py tests/test_tracking.py tests/test_cross_file.py` passed all 56 cases. The full suite passed all 283 tests.

- Tool results. The focused run across tool-result, graph, operation, and integration tests passed all 140 cases. `uv run --offline python -m pytest -q` passed all 274 tests and `uv run --offline python -m evaluation.run` matched all 126 labels.

- SDK coverage diagnostics. `uv run --offline python -m pytest -q tests/test_agent_invocation.py` passed all 25 cases. The full suite passed 266 tests. `uv run --offline python -m evaluation.real --omit-timing` verified all five pinned scopes returned status 2 with file and line diagnostics, with no new findings.

- Approval evidence. `uv run --offline python -m pytest -q tests/test_release.py tests/test_privileged_operations.py tests/test_scan.py` passed all 45 cases. The full suite passed 256 tests and `uv run --offline python -m evaluation.run` matched all 126 synthetic labels.

- File replacement approval. `uv run --offline python -m pytest -q tests/test_privileged_operations.py` passed all 19 cases. `uv run --offline python -m pytest -q` passed all 256 tests.

- Deletion approval. `uv run --offline python -m pytest -q tests/test_privileged_operations.py` passed all 12 cases. `uv run --offline python -m pytest -q` passed all 249 tests.

- Uploaded files. `uv run --offline python -m pytest -q tests/test_upload_sources.py tests/test_email_sources.py` passed all 16 cases. `uv run --offline python -m pytest -q` passed all 237 tests.

- Email source. `uv run --offline python -m pytest -q tests/test_email_sources.py` passed all eight focused cases. `uv run --offline python -m pytest -q` passed all 229 tests.

- GitHub pull request source. All nine GitHub source tests and all 221 tests passed. All 126 synthetic labels matched.

- GitHub issue source. All five focused tests and all 217 tests passed.

- Retrieval source. All six focused tests and all 212 tests passed. All 126 existing synthetic labels matched.

- Hosted CI on `b1635b0`. All ten Windows and Linux jobs for Python 3.11–3.15 passed. The hosted scan passed, and its archived SARIF and Markdown reports were downloaded and inspected. [Test matrix](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50140058737) · [Scan run](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50140058877)

- Install matrix. Built and installed a wheel in a fresh Windows Python 3.13.7 environment. All 206 tests passed and the installed CLI produced the expected SARIF findings from outside the checkout.

- GitHub Actions scan. Ran the workflow's PowerShell steps locally against findings and incomplete input. Both reports existed before the gate returned the original status. Hosted artifact upload remains to be exercised.

- Severity threshold. All 206 tests passed. The wheel-installed CLI returned 0 for clean and below-threshold cases, 1 at the threshold, and 2 for an incomplete scan.

- SARIF export. Both focused tests and all 204 tests passed. Validated finding and partial-scan CLI reports against the official OASIS SARIF 2.1.0 JSON schema.

For each task, record the checklist item, the command or manual check, and the result. Leave blocked items unchecked and record what is needed to resume.

- Tracker setup. Verified local links and the workflow anchor. Ran `.venv\Scripts\python -m pytest -q` and all 168 tests passed.
- Async invocation. All 4 invocation regressions and all 172 working-tree tests passed with `uv run --offline python -m pytest`. The isolated patch also passed all 27 tests against the committed baseline.
- Assignment aliases. All 10 invocation regressions and all 178 working-tree tests passed. The isolated patch passed all 33 tests against the committed baseline.
- Coverage diagnostics. All 15 invocation regressions and all 183 working-tree tests passed. The isolated patch passed all 38 tests against the committed baseline. The evaluator matched all 126 existing labels.
- Module index. All 186 tests passed with `.venv\Scripts\python -m pytest -q`, including the three new index tests.
- Imported tool registration. All 195 tests passed, including six import forms and three partial-scan cases.
- Imported helpers. All 198 tests passed, including cross-file source and operation traces and a cross-file cycle bounded by the existing helper limit.
- Cross-file CLI parity. All 13 cross-file tests and all 199 tests passed. The evaluator matched all 126 existing synthetic labels.
- Repository selection. Verified the upstream metadata and the exact source-file inventory for each scope. Recorded revisions and file digests in [the repository manifest](../../evaluation/real_repositories.json).
- Repository labelling. Verified unique labels, all seven rule IDs, all five repository IDs, and the exact source anchors against the manifest digests. [Review protocol](../../evaluation/real_review.md)
- Public repository scoring. All 16 labels reproduced across two untimed runs. The sample yielded nine true negatives, zero false positives, one AGT004 miss, six unsupported observations, and one incomplete scan. All 202 regression tests passed and all 126 synthetic labels matched.
