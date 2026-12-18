# Agentic Auditor implementation plan

Based on [the project brief](./Project%20Doc%20Agentic%20Auditor.md), sections 1–10. The original planning assumptions follow this release summary.

## Release architecture

1. The [scanner](../../auditor/scanner.py) reads bounded local files. Credential checks run independently of Python analysis. The [MCP detector](../../auditor/detectors/mcp.py) inspects configuration without starting a server.
2. The [project index](../../auditor/project.py) resolves explicit local imports. [Framework adapters](../../auditor/frameworks.py) recognize LangChain and OpenAI registrations and calls. [Analysis](../../auditor/analysis.py) binds capabilities to individual agents and follows supported helpers.
3. Evidence traces link an external source to a message or tool result, the receiving agent, registration, any recognized approval and the operation. Terminal, Markdown and SARIF reports share the scan result. The permission graph uses AGT006 traces.
4. The scanner offers review-only patches for selected AGT001 through AGT005 forms. Tests apply patches to disposable fixtures. The bundled demo uses an in-memory outbox. See the [release checks](../release-validation.md#sections-10-and-11).

## Original proposal

**Build one complete case first.** A developer should be able to see which external text reached which agent, which action that agent could request, and where to require authorization. The key test is whether the scanner stays quiet when the same tool belongs to a different agent.

**Planning assumption** — two contributors, 24–36 elapsed hours. A owns the demo, CLI, secrets, reports and fix previews. B owns Python analysis, rule matching and flow tests. Both review the demo and acceptance tests. For a solo build, follow the dependency order below and stop at the first complete demo before expanding rule coverage. Re-estimate after the first working scan.

## 1. Gaps and decisions

| Priority | Gap in the brief | Proposed decision |
| --- | --- | --- |
| P0 | Sections 2.1 and 9 leave agent registration and SDK support open. File proximity could produce a false path. | Start with one [LangChain Python agent pattern](https://docs.langchain.com/oss/python/langchain/agents). Resolve a literal tool list at `create_agent` and match the resulting agent variable to its `invoke` call. |
| P0 | Section 2.1 calls prompt construction a sink. The goal also requires a dangerous tool. | Record two distinct relationships. Data flows into a message. A specific agent has permission to call a tool. Report the second as available capability and never claim the tool actually ran. |
| P0 | Sections 2–4 mix optional exploit verification with a required replay. | Run a deterministic simulation on the bundled fixture only. Keep replay results separate from static findings. Never import, run or send input to scanned projects. |
| P0 | Delimiters could make AGT006 disappear while the agent still has the same permissions. A model-supplied confirmation flag has a similar problem. | Keep the flow visible after formatting changes. Require a policy check outside model control for consequential actions. See OWASP on [prompt injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) and [excessive agency](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/). |
| P0 | Evidence, errors, patch context and LLM requests could expose the secrets being reported. | Default to offline operation. Store locations and labels instead of raw values. Suppress diffs touching sensitive context. Never send files or findings to a provider during a scan. |
| P1 | AGT007 says “committed,” but walking files only establishes local presence. MCP is both in scope and stretch. | Report suspected credentials in local Python, prompt literals, `.env` and `mcp.json`. Use “tracked” only with index evidence. Defer history checks and MCP permission analysis. |
| P1 | AGT005 covers destructive actions, while the demo suggests sending email. Broad descriptions have no rule ID. | Explicitly include outbound sends in AGT005 as high-impact actions. Start with a small documented API list. Treat descriptions as context only. |
| P1 | The schema lacks trace locations, confidence, deduplication and scan completeness. | Adopt the contract below. Make unsupported analysis visible so a partial scan cannot look clean. |
| P1 | Section 6 has no time for calibration, integration failures or patch regression tests. | Reserve the last four hours of the first day for validation. Expand from three to seven rules only after the demo passes. |
| P2 | The pitch assumes competitors lack this capability and asks for an incident without supporting evidence. | Demonstrate the path, reviewable change and replay. Cite OWASP for the risk category. Verify any named incident or comparative claim separately before using it. |

## 2. Define the first acceptance test

Create a synthetic support bot in `demo/victim_agent/`. Keep the agent, tool and message construction in one Python module. Supply a local page through a stubbed HTTP client and use a scripted model response. The email adapter writes only to an in-memory outbox. No live accounts, external calls, shell execution or genuine credentials are needed.

1. **Baseline.** A local page enters the support agent's message. The scripted model proposes a send. The unguarded mock records one unapproved message. Include one synthetic credential recognized by the pinned secret scanner in a separate config fixture.
2. **Scan.** Expect exactly AGT005 at the send operation, AGT006 at the agent invocation with the path below, and AGT007 at the redacted config location. Assert their actual file and line numbers in a checked-in expectation file.
3. **Review.** Preview a diff that checks a trusted approval store before dispatch. A developer accepts it on a disposable copy. The scanner never writes the patch into the target.
4. **Replay.** With identical input and proposed action, the unapproved outbox count drops from one to zero. An independently approved request still sends exactly once. Changing the approved recipient or body invalidates approval.
5. **Rescan.** The recognized guard resolves AGT005. AGT006 remains with a note about the guard because the agent still receives external text and retains the tool. AGT007 remains until the fixture credential is removed. Removing the tool registration should eliminate the linked flow.

Example of the evidence a reviewer should see, with illustrative locations

```text
AGT006  high  support.py:24
  support.py:21   External page text enters the program
  support.py:23   The text is included in a user message
  support.py:24   support_agent receives the message
  support.py:17   support_agent has send_email registered
  support.py:10   send_email can dispatch a message (AGT005)
  Review          Require independent approval before dispatch
```

The replay tests authorization under a fixed proposed action. It cannot establish how a live model would respond to the page or whether any scanned application is exploitable.

## 3. Build in dependency order

Hours are elapsed from kickoff. The first 24 hours target a working demo with all three detector families. The full seven-rule target uses the remaining 12 hours. If the event ends early, publish the implemented rule list and outstanding limitations.

| Step and hours | Owner | Work and dependencies | Exit check |
| --- | --- | --- | --- |
| 1 · 0–2 | Both | Agree on the example above. A builds the mock outbox, local inputs and replay. B writes expected findings, a separate-agent counterexample and a guarded variant. | Baseline and guarded simulations behave differently. Both accept the approved action. |
| 2 · 2–4 | A + B | A creates `pyproject.toml`, a locked environment, `auditor/cli.py` and `walker.py`. B defines `finding.py`, the shared analysis records and test helpers. | A fresh install exposes `agent-auditor scan PATH`. The same file list and test finding appear on repeated runs. |
| 3 · 4–8 | B | Parse Python once in `auditor/analysis.py`. Index imports, functions, tool registration, agent bindings and invocations. Start `detectors/tools.py` with AGT005 for the fixture's send API. | The registered wrapper points to the correct operation. A similarly named unrelated function produces no finding. |
| 4 · 4–8 | A | In parallel with step 3, implement `detectors/secrets.py` and a minimal terminal reporter. Wrap [detect-secrets](https://github.com/Yelp/detect-secrets) with pinned settings, network verification disabled and no target-supplied plugins. | A synthetic match is reported once and redacted. An empty placeholder is quiet. Backend failure marks the scan incomplete. |
| 5 · 8–13 | B | Use step 3's index in `detectors/flows.py`. Track page text through local assignments, f-strings and message dictionaries to the receiving agent. Join to that agent's registered capabilities. | The positive path includes all five locations. Separate agents, unused page text and an empty tool list do not produce AGT006. |
| 6 · 8–13 | A | Use step 2's contract for `reporters/terminal.py` and `reporters/markdown.py`. Add severity sorting, path rendering, scan coverage and CLI status codes. | Both formats contain the same findings in the same order. Escaped filenames and evidence cannot change terminal formatting or Markdown structure. |
| 7 · 13–16 | Both | Integrate steps 3–6. Run from a clean directory against the bundled demo and a second fixture with renamed variables and different line numbers. | Both reports match expected paths and locations. No rule depends on demo filenames or hard-coded line numbers. |
| 8 · 16–20 | A + B | A implements the approval template and unified diff in `fixes/generator.py`. B adds guard recognition and tests for unapproved, approved and modified requests. | The reviewed change parses, applies to a temporary fixture copy and produces the expected replay and rescan results. Unknown approval APIs receive manual guidance. |
| 9 · 20–24 | Both | Run the release checks below, document supported syntax in `docs/rules.md`, rehearse and record the three-minute demo. | **24-hour checkpoint** — AGT005–007, three detector families, offline CLI, two reports, one reviewed patch and repeatable replay. |
| 10 · 24–30 | A + B | B adds AGT001–004 in order with a positive and negative test per rule. A adds rule guidance, narrowly applicable templates and report tests. | Publish only passing rules. Each supported template has a clean application test and an unsafe-to-patch example that yields advice only. |
| 11 · 30–33 | Both | Add `.format`, message appends and one additional source pattern if time permits. Run a held-out set of small hand-labelled examples. Track misses and false alarms by rule. | Record counts and unsupported cases. Remove noisy patterns or narrow their scope before release. |
| 12 · 33–36 | Both | Freeze changes. Reinstall, rerun all tests, update README and rule matrix, regenerate the sample Markdown report and record a backup if the demo changed. | **36-hour target** — seven documented rules, validated fix previews for supported shapes, clean-install instructions and an offline demo. |

## 4. Implementation contracts

### Scanner

- **Inputs.** Begin with Python 3.11, standard-library `ast`, `argparse`, `difflib` and `pytest`. Pin the demo SDK separately so scanning requires no model SDK, API key or target dependencies.
- **Discovery.** Walk regular files in stable relative-path order. Skip VCS metadata, virtual environments, caches, build outputs, symlinks and directory junctions. Enforce a configurable size limit, initially 1 MiB per file. Record skipped files by reason. Do not load target environment variables, configuration as executable code, or repository plugins.
- **Analysis.** Track assignment order within one function or module scope. Support direct imports and simple aliases. Resolve same-file registered functions through a literal list or a local name bound to one. Follow model-visible parameters into the relevant operation, excluding injected context. Track overwrites so a later constant can replace an earlier external value.
- **Limits.** Defer cross-file calls, arbitrary helpers, runtime tool factories and complex branching. Emit a diagnostic for recognized but unresolved registrations or paths. Never pair every source with every tool. A syntax error in one file must leave other files and independent secret checks running.
- **Output.** Keep the brief's `Finding` fields. Add `confidence`, ordered `trace` entries with kind, relative file, line and label, plus optional related rule IDs. Use one-based lines. Keep `verified` unset on static scans. Store sanitized guidance separately from an optional diff. Keep diagnostics and coverage counts on a separate `ScanResult`.
- **Ordering.** Deduplicate by rule, primary location and distinct source/agent/tool identities. Sort by severity descending, then path, line, rule and trace. Use confidence for strength of evidence, severity for potential impact. Reserve critical for a documented escalation criterion outside this first release.
- **CLI.** Proposed usage is `agent-auditor scan ./demo/victim_agent --markdown ./report.md --show-fixes`. Write only the explicitly requested report. Return 0 for a complete scan with no findings, 1 for complete with findings and 2 for errors or incomplete analysis, even when findings exist. Distinguish exclusions from unreadable, oversized or unsupported inputs. State coverage on a zero-finding run.

### Rule matrix

These are initial defaults for a narrow set of supported patterns. Each row supplies a regression test pair. AGT001–005 require evidence of registration. AGT007 runs independently.

| Rule | Positive case and starting severity | Negative case or qualification | Remediation |
| --- | --- | --- | --- |
| AGT001 | **High** — model input reaches shell command text, an executable choice, `eval` or `exec` | Fixed program and validated arguments with no shell or dynamic evaluation | Prefer a library API. Only suggest a fixed executable and validated argument list where semantics are clear. |
| AGT002 | **High** — model input is interpolated into SQL passed to an execution API | Bound values with a constant query | Use driver-specific parameter binding. Review dynamic identifiers separately. |
| AGT003 | **High** for writes, **medium** for reads — an unrestricted model path reaches a file operation | Model selects a key in a fixed map of approved files | Scope operations to approved resources. Unknown path validators need review. |
| AGT004 | **High** — model controls a request destination | Constant destination with data passed only as query parameters | Map business operations to trusted destinations. Review redirects and network policy separately. |
| AGT005 | **High** — registered send or delete operation lacks a recognized independent authorization check | Trusted guard covers that exact operation on every supported path. A model-provided Boolean does not qualify. | Require approval bound to the action and arguments. Document any assumed trust in the guard. |
| AGT006 | **High** — external text reaches an agent with a linked unguarded high-impact capability | Separate agent or absent capability gives no linked flow. Recognized restricted capability lowers severity to **medium**. | Remove unnecessary tools or enforce downstream permissions. Delimiters are supplemental context only. |
| AGT007 | **High** — a backend match indicates a likely credential in source, prompt or config | Empty example, environment reference or filename alone is insufficient | Redact values, remove embedded secrets and recommend rotation for exposed credentials. Never print a secret in a removal diff. |

### Fix previews

1. Select a template by rule and AST shape. Start with the known approval interface. Add fixed operation allowlists, constrained argument lists and optional content labels as coverage grows. A label-only change must leave the risk visible.
2. Require existing trusted policy data or an approval interface. Never invent an approved destination, assume a helper exists or silently change an operation. For shell cases, account for argument injection even when shell parsing is disabled, as described in the [OWASP command injection guidance](https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html).
3. Render in memory, reparse, limit changed lines to the intended region and inspect added and removed context for sensitive content. If any check fails, return manual steps. Only the test harness applies diffs to disposable copies of owned fixtures.
4. Defer optional LLM adaptation and triage until deterministic previews pass. Require explicit opt-in, a reviewed data-sharing policy, minimal redacted input and validation of the returned diff. Model advice must never suppress a deterministic finding or change scan status.

## 5. Release checklist

The [release validation record](../release-validation.md) links the verification results and demo artifacts.

- [x] Install in a fresh environment and run the documented scan from a path containing spaces. Confirm no target files change and no external requests occur.
- [x] Run positive and negative fixtures for every shipped rule. Assert exact IDs, locations, severity, trace order and absence of duplicates. Keep the two-agent counterexample in every regression run.
- [x] Test an unreadable file, syntax error, oversized input, unresolved tool list and failed secrets backend. Confirm partial results survive and return status 2. Cover statuses 0 and 1 separately.
- [x] Capture stdout, stderr, Markdown and diffs. Search all four for the synthetic secret and fail on any occurrence. Check that terminal escapes and Markdown from scanned content are inert.
- [x] Repeat the scan twice and compare outputs byte for byte. Check the reviewed patch against a temporary copy, then test the denied and legitimate actions and inspect residual findings.
- [x] Report counts of true positives, false positives and missed labelled cases by rule. A clean fixture suite establishes regression coverage only. Avoid accuracy claims about other repositories.
- [x] Deliver a README, rule catalogue, example report, test command, limitations and backup recording. List any deferred rules or templates explicitly.

### Three-minute walkthrough

| Time | Show |
| --- | --- |
| 0:00–0:30 | Introduce the support bot and show one unapproved entry in its local outbox. Label the simulation. |
| 0:30–1:20 | Run the scanner. Follow AGT006 from page to agent to tool, then point to AGT005 and the masked AGT007 finding. |
| 1:20–2:00 | Review the approval diff and switch to the reviewed fixture copy. |
| 2:00–2:40 | Replay the same proposal. Show zero unapproved sends and one successful approved send. |
| 2:40–3:00 | Rescan and explain why the external-input path and credential warning remain. |

## 6. After the demo

1. Completed the permission graph from existing traces. Solid edges show data movement and dashed edges show tool availability. See the [sample graph](../demo-permissions.dot).
2. Expand labelled coverage to cross-file helpers, retrieval, issue and email sources. Add another SDK only after the first adapter passes shared conformance tests.
3. Add SARIF and CI integration using stable rule IDs and explicit incomplete-scan behavior. Evaluate the scanner on authorized repositories before publishing aggregate results.
4. Revisit optional LLM suggestions and controlled verification in an isolated test environment with a separate safety review. Keep live execution outside the scanner. Leave broader MCP analysis, TypeScript and the browser extension for separate milestones.
