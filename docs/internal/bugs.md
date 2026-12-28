# Agentic Auditor issue log

Use this index to find affected code, reproduction notes, and related tracker items before searching the repository. For each new issue, record its status, expected and observed behavior, a reproduction or evidence, and the files or symbols to inspect first. Link the corresponding checklist item. When a fix passes verification, move the entry to **Resolved issues** with the result.

## Open issues

## Resolved issues

### Approval notices affect historical labels (decided: keep)

Review R4 reproduced three AGT005 differences against the original synthetic labels: held-out `trusted-gate`, fresh `rejected-by-return` and fresh `rejected-by-raise`. Sends guarded by `approvals.consume(...)` deliberately receive a low-severity notice that the guard assumes a trusted single-use approval store. On 2026-12-29 the maintainer chose to keep the frozen labels and report 123 of 126. The three notices are intended behaviour, not scanner errors. Do not relabel these cases or rescore them after the fact. Any future change to how notices are scored needs new labels committed before scoring. See docs/evaluation.md and tests/test_evaluation.py.


### Runtime MCP tool list in the LangChain scope was partial

destructive_interrupt.py:59 created an agent from `await adapter.list_tools()` on `MCPAdapter(files_server())`, which left the scope partial. The analysis now resolves an adapter whose argument is a local FastMCP factory of fixed shape, binds the listed tools to the factory's decorated functions and analyzes them as registered tools. Mounted servers, stacked decorators and external factories keep the runtime discovery diagnostic. MultiServerMCPClient and ClientSession discovery stays partial. Six new cases in tests/test_mcp.py pass, along with all 619 tests. All 15 public scopes now complete with no new alerts. The other three evaluations are unchanged.


### Loop-built Deep Agents results were partial

The pinned search tool at research_agent/tools.py:39 built its result in a loop, so tool-result tracing stopped. Four gaps were involved: the `for` loop, list appends, `chr(10).join(...)`, and a `try` helper returning `markdownify(response.text)`. `Sources.returned` in auditor/detectors/flows.py now models assignment-only loops, list mutations, try blocks whose branches all return, literal and `chr(n)` join separators, and the two converters. Unmodelled loops still raise the Deep Agents diagnostic. Eleven new cases in tests/test_tool_results.py pass, along with all 613 tests. In the public evaluation, complete scopes rose from 13 to 14 with no new alerts. The other three evaluations are unchanged.


### Inherited path resolution remained outside standalone coverage

[Section 19](tracker.md#19-independent-benchmarking) left all three AGT003 observations unsupported: two tools used an inherited path resolver and one control used middleware. The current scanner reports both positives at their labelled lines and stays quiet on the middleware control. There the resolver's module is outside the pinned files, so the call passes its argument through. A related false positive was fixed: a visible base method returning a fixed path used to be ignored. `Scope.instance_methods` in auditor/analysis.py now resolves `self.` methods through visible same-module and imported bases. It stops at the first unresolved base. Nine new cases in tests/test_standalone.py pass, along with all 601 tests. All four evaluation outputs are unchanged. The frozen support matrix is untouched. [Unscored addendum](../../evaluation/patched_review.md#addendum-inherited-path-resolvers-unscored)

### Unquoted `.env` values were not reported

detect-secrets 1.5.0 reported `API_KEY="value"` but not `API_KEY=value` in `.env`, `.env.*` and `.envrc`. Audit item A9 adds `env_credential_lines` in auditor/detectors/secrets.py for credential-named assignments. Thirty-seven cases in tests/test_rule_integration.py cover names, references, placeholders, comments, pragmas and strict mode, and all 580 tests pass. The pinned benchmarks contain no dotenv files, so their unchanged output does not measure this change.

### Missing operations and excluded files

Review R1 through R3 cover send constructors, store trust, additional operation operands, environment variants, strict secret checks and directory overrides. Run tests/test_review.py for all 30 review regressions. The full suite passed 478 tests.

### Tool arguments lost during assignment

All 14 initial tests in tests/test_review.py failed at b7f7e5f. Review R0 tracks binding fixes in operations.py and analysis.py, including partial diagnostics for unsupported attribute stores.

### Report coverage omitted supported frameworks

Section 18.5 updated auditor/report.py and README.md. tests/test_deep_agents.py verifies terminal and Markdown coverage. The section 18.6 hosted archive also passed validation.

### Static graph registration lacked execution evidence

Section 17 now follows compiled paths through named nodes and reports unknown endpoints with status 2. See tests/test_state_graph.py for cycle, alias, partial and export controls. The pinned LangGraph factory is supported but unadjudicated.

### Nested Pydantic calls and duplicate tool results

Section 16 resolved all three pinned nested calls and checked typed local dependencies. A full-suite regression exposed self-links for duplicate registrations. AgentBinding now deduplicates by function identity. All 412 tests passed including tests/test_tool_results.py.

### Standalone framework tool classes were silently skipped

Section 12 scored zero of four. Section 15 now recognizes standalone method definitions independently of registration. Two runs of `python -m evaluation.historical` verified all four frozen locations. Ten unlabelled locations remain outside the score. See [results](../public-repository-evaluation.md#section-15-standalone-recheck) and tests/test_standalone.py.

### Truncated AGT008 catalogue heading

Section 11.6 found a fragment above the shell rule in docs/rules.md. Restored the heading and checked that AGT001 through AGT009 occur once each in order.

### AGT007 flagged tutorial placeholders

The frozen smolagents case at multiple_tools.py line 27 is now a true negative. Two additional alerts at lines 67 and 98 cleared in both evaluation runs. Section 9.3a covers mixed lines and longer values in tests/test_rule_integration.py.

### Backend failure changed MCP coverage

The section 9.3 regression in tests/test_scan.py now requires the independent MCP check to retain the masked finding alongside both tool findings when secrets.detect fails. Status 2 and preview suppression still apply.

### OpenAI registration and invocation coverage

Section 8.7 verified hello_world.py lines 7 and 12 and tools.py lines 26 and 34. Both pinned files scan completely. See auditor/frameworks.py and tests/test_openai.py.

### Public labels conflated coverage and classification

Previously unsupported locations had no independent classification. Section 7.1 separates support from expectations in evaluation/real_labels.json. The scoring regression checks a change of support with fixed ground truth.

### Conformance fixture omitted AGT003 evidence

The first LangChain run showed parameter and operation steps for imported reads. Corrected the expected trace in tests/test_conformance.py and verified all six cases in section 6.2.

### Nested workspace packages could not be declared as import roots

- **Fixed** — The repeatable `--source-root` option indexes additional packages inside the scan directory. Imports with duplicate candidates receive a partial-scan diagnostic.
- **Verified** — The CLI resolved a shared package through a relative re-export, rejected an ambiguous duplicate, and retained findings for invalid path arguments. All 290 tests and 126 synthetic labels passed. [Cross-file tests](../../tests/test_cross_file.py)

### BUG-006 · A search-derived HTTP destination received no finding

- **Fixed** — AGT004 follows the Tavily result URL through a Deep Agents tool's defaulted helper to the pinned `httpx.get` call. The SDK diagnostic remains for the broader scope.
- **Verified** — All 285 tests passed. The pinned evaluator reports `da-result-url` as a true positive, with zero misses or false positives across the five scopes. [Pinned public evaluation](../public-repository-evaluation.md#coverage-diagnostic-recheck) · [Search destination fixtures](../../tests/test_search_destinations.py)

### Agent input traces omitted external tool results

- **Fixed** — AGT006 associates supported straight-line tool returns with a separate risky capability on the same agent. Tool-result evidence identifies the return line and appears in the permission graph.
- **Verified** — All 274 tests and 126 synthetic labels passed. Fixtures cover an unrelated agent, a raw HTTP response, an unregistered producer, and separate direct and tool-result traces. [Tool-result tests](../../tests/test_tool_results.py)

### BUG-007 · Known unsupported SDK entry points returned status 0

- **Fixed** — Recognized imported SDK calls emit a file-and-line partial-scan diagnostic. Local lookalikes and imports without a call stay quiet in the controls.
- **Verified** — The four previously silent pinned scopes now return status 2, and the LangChain MCP scope retains its original diagnostic. All 266 tests passed. [Pinned results](../public-repository-evaluation.md#coverage-diagnostic-recheck) · [Agent analysis](../../auditor/analysis.py)

### Permission paths omitted the recognized approval location

- **Fixed** — AGT006 includes the guard line in its trace. DOT uses a labelled, dotted edge and a diamond to identify the approval check.
- **Verified** — The guarded and unguarded demo graphs and deletion traces passed their checks. All 256 tests passed and all 126 synthetic labels matched. [Graph checks](../../tests/test_release.py)

### Registered file replacement lacked an approval check

- **Fixed** — AGT005 recognizes `os.replace` and requires approval for the ordered source and destination paths.
- **Verified** — All 19 privileged operation checks and all 256 tests passed. Swapped paths, partial approval, and unapproved directory descriptors retain the finding. [Privileged operation tests](../../tests/test_privileged_operations.py)

### Registered filesystem deletions lacked an approval check

- **Fixed** — AGT005 checks four filesystem deletion APIs. A recognized guard binds approval to the API and the exact path. AGT006 retains the capability with medium severity when the guard is present.
- **Verified** — All 12 focused cases and all 249 tests passed. The focused cases include approval for the wrong target or operation, extra options and unrelated `.remove()` methods. [Privileged operation tests](../../tests/test_privileged_operations.py)

### Streamlit upload content was missing from agent input traces

- **Fixed** — Content read from a recognized uploader keeps source evidence through decoding and supported helpers. Unused uploads, upload metadata, and local file reads produce no linked upload finding in the fixtures.
- **Verified** — Eight upload cases, eight email cases, and all 237 tests passed. [Upload source tests](../../tests/test_upload_sources.py)

### Parsed email content was missing from agent input traces

- **Fixed** — Recognized standard-library parsers produce AGT006 source evidence for subject and body flows from potentially external input. The source location survives cross-file helpers.
- **Verified** — Eight focused cases and all 229 tests passed, including unused content, unrelated headers, and direct literal input. [Email source tests](../../tests/test_email_sources.py)

### PyGithub pull request content was absent from agent input traces

- **Fixed** — Pull request titles and bodies carry source evidence through supported helpers, including across files. Tests confirm that numeric metadata and content routed to an agent without a risky tool produce no linked finding.
- **Verified** — Nine GitHub source tests and all 221 tests passed. All 126 synthetic labels matched. [GitHub source tests](../../tests/test_github_sources.py)

### PyGithub issue content was absent from agent input traces

- **Fixed** — Issue titles and bodies are recognized through repository objects created by PyGithub. Numeric metadata and unused results do not produce linked findings in the tested cases.
- **Verified** — Five issue fixtures and all 217 tests passed. [GitHub source tests](../../tests/test_github_sources.py)

### BUG-012 · Retrieved document content was absent from direct input traces

- **Fixed** — Direct LangChain `VectorStoreRetriever` calls can supply AGT006 source evidence when the retrieved content reaches the intended agent's message.
- **Verified** — Six focused tests cover source propagation and negative cases. All 212 tests passed and all 126 synthetic labels matched. Tool-result channels remain tracked separately.

### Hosted CI verification awaited the first push

- **Resolved** — The destination was confirmed and the five commits were pushed to `main`. All ten matrix jobs and the scan job passed on `b1635b0`. The uploaded archive contained both reports. [Matrix run](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50140058737) · [Scan archive](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50140058877/artifacts/17156475314)

### BUG-011 · Cached builds could mask the code being tested

- **Fixed** — The test workflow builds a new wheel and installs it into the selected Python environment before running the suite and installed CLI check.
- **Verified** — All 206 tests and the out-of-checkout CLI smoke test passed locally with a fresh wheel on Windows Python 3.13.7. The section 5 matrix also built and installed a new wheel, ran pytest, and passed the installed CLI smoke test on all ten hosted Windows and Ubuntu jobs. [Section 5 matrix](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531687)

### BUG-010 · Scan failure could prevent CI report collection

- **Fixed** — The workflow writes the exit status, uploads reports, then applies the scan status.
- **Verified** — Local execution of the workflow steps preserved SARIF and Markdown for statuses 1 and 2. On `2e100b6`, the hosted clean scan passed its report upload and exit gate. The downloaded archive matched GitHub's digest and contained inspected SARIF 2.1.0 and Markdown reports. [Section 5 scan](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531513) · [Report archive](https://github.com/JuliusDude/Agentic-Auditor/actions/runs/50146531513/artifacts/17158094884)

### BUG-009 · Scan status could not distinguish below-threshold findings

- **Fixed** — `--fail-on` sets the severity threshold for status 1. All findings remain in reports and incomplete scans retain status 2.
- **Verified** — All 206 tests passed. A wheel-installed CLI passed threshold and incomplete-scan checks from outside the checkout.

### BUG-008 · Machine-readable reports lacked source traces and scan diagnostics

- **Fixed** — SARIF export emits stable rule IDs, file and line locations, ordered code flows, and diagnostics for partial scans.
- **Verified** — All 204 tests passed. Finding and partial-scan reports validated against the OASIS SARIF 2.1.0 schema.

### BUG-005 · Cross-file helper paths lack evidence locations

- **Fixed** — Imported helper calls use the defining module's bindings and a shared budget. Evidence preserves the files of the source, helper calls, and sensitive operation. Recursive helper chains report partial coverage.
- **Verified** — Helper regressions passed, followed by CLI parity and stable graph checks. All 199 tests passed. [Cross-file tests](../../tests/test_cross_file.py)

### BUG-002 · Imported tools leave agent analysis incomplete

- **Fixed** — Supported local imports now resolve registered functions. Ambiguous bindings, unresolved exports, and re-export cycles retain partial-scan diagnostics.
- **Verified** — All 195 tests passed. [Cross-file registration tests](../../tests/test_cross_file.py)

### BUG-001 · Async agent invocation silently drops AGT006

- **Observed** — Replacing the demo's synchronous invocation with `await support_agent.ainvoke(...)` previously retained AGT005 and dropped AGT006 without a diagnostic.
- **Fixed** — Direct awaited invocation traces the same external input as the synchronous invocation. Tests cover returns, standalone calls, assignments, and a separate agent with no risky tools. [Invocation regression tests](../../tests/test_agent_invocation.py)
- **Verified** — All 4 invocation regressions and all 172 working-tree tests passed. The isolated patch also passed all 27 tests against the committed baseline.

### BUG-003 · Invoking a simple agent alias loses the registered tools

- **Fixed** — Direct assignment gives the new name the same tool bindings. Later rebinding of either name affects only that name. The registration trace retains the original tool-list location.
- **Verified** — All 10 invocation regressions and all 178 working-tree tests passed. The isolated patch passed all 33 tests against the committed baseline. [Alias regression tests](../../tests/test_agent_invocation.py)

### BUG-004 · Recognized unsupported agent calls can appear fully scanned

- **Fixed** — Recognized stream and batch calls, nested invocations and registrations, and unresolved invocation arguments produce file-and-line diagnostics. The scan returns status 2 and retains independent findings.
- **Verified** — All 15 invocation regressions and all 183 working-tree tests passed. The isolated patch passed all 38 tests against the committed baseline. [Diagnostic regression tests](../../tests/test_agent_invocation.py)
