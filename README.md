# Agentic Auditor

Agentic Auditor scans Python agents offline and shows how tool inputs reach sensitive operations.

```text
AGT001  HIGH  agent.py:9
  Registered tool: Command or code execution (medium confidence)
  A tool argument can influence command text, the executable or evaluated code.
    agent.py:6  Tool input to run_command
    agent.py:9  Command or code execution
```

In this example, a tool receives a command, unpacks it into a variable and passes it to `os.system`. Review the input and operation at the reported lines.

**A clean scan cannot establish that code is safe.** Check skipped paths, diagnostics and the [supported patterns](docs/rules.md). Dynamic calls and unfamiliar frameworks can hide operations.

[Release notes](docs/release-notes.md) · [Product pitch deck](docs/agentic-auditor-pitch.pptx) · [Architecture](docs/internal/IMPLEMENTATION_PLAN.md#release-architecture) · [Release validation](docs/release-validation.md#sections-10-and-11)

## Rule coverage

| Rule | What the scanner checks | Default severity |
| --- | --- | --- |
| AGT001 | Model input controls a command, executable or evaluated code | High |
| AGT002 | Tool input reaches the SQL statement | High |
| AGT003 | Tool input selects a file path | Medium for reads, high for potential writes |
| AGT004 | Tool input or a recognized search result controls an HTTP request destination | High |
| AGT005 | Send, deletion or replacement needs approval review | High, low for assumed send guards |
| AGT006 | External content reaches an agent with a flagged capability | High, or medium for reads and recognized approval guards |
| AGT007 | Possible credential in local code or configuration | High |
| AGT008 | MCP terminal server explicitly permits commands by default | Critical |
| AGT009 | MCP filesystem server exposes a volume or share root | High |

AGT001–005 inspect registered functions including explicit FastMCP tools and standalone LangChain and CrewAI `BaseTool` methods. Standalone reports mark agent registration as unconfirmed. AGT006 reports each linked operation separately. AGT007 runs independently. AGT008 and AGT009 check recognized MCP server configurations. See the [rule reference](docs/rules.md) for supported APIs and limitations.

## Scan a directory

```powershell
uv run --offline agent-auditor scan demo/victim_agent --markdown baseline.md --show-fixes
```

The CLI prints a report and creates the requested Markdown file only if it does not already exist. It never applies a fix. Both sample scans intentionally exit with **1**.

| Exit | Meaning |
| --- | --- |
| 0 | No findings within supported coverage |
| 1 | Findings present |
| 2 | Invalid input, incomplete analysis or report error. Inspect any partial findings. |

The scanner reads regular UTF-8 Python files (`.py` and `.pyw`), the code cells of version 4 Jupyter notebooks, `.env`, `.env.*`, `.envrc`, `mcp.json`, `.mcp.json` and `claude_desktop_config.json`. It checks `.yml` and `.yaml` files for credentials only, so an oversized or non-UTF-8 YAML file also produces a partial-scan diagnostic. It skips links, junctions and common environment, cache and build directories. Reports list skipped paths. A skipped `build` or `dist` directory that contains Python makes the scan partial (status 2), so code there cannot pass unreviewed. Notebook findings count lines through the extracted script: an `# In[n]:` line before each code cell, with magics and shell escapes kept as commented lines. Use `--include-dir build` to include matching directories, `--strict-secrets` to ignore inline secret allowlists and `--config policy.toml` for [custom sends and approval stores](docs/rules.md#agt005--unapproved-privileged-operation). The default limit is 1 MiB per file. Override it with `--max-bytes`. It does not run scanned projects, contact model providers, verify credentials online or inspect Git history.

For a monorepo, declare import roots relative to the scan directory, for example `agent-auditor scan . --source-root apps/agent/src --source-root libs/shared/src`. If two configured roots provide the same imported module, the scanner reports an ambiguous import and returns status 2.

The [sample report](docs/example-report.md) and [demo walkthrough](docs/demo-walkthrough.mp4) show the baseline findings, the suggested approval check and the guarded result. All nine rules provide guidance. With `--show-fixes`, AGT001–005 can produce [review-only diffs](docs/rules.md#fix-previews) for specific patterns.

## Generate the agent permission graph

```powershell
uv run --offline agent-auditor scan demo/victim_agent --graph permissions.dot
dot -Tsvg permissions.dot -o permissions.svg
```

The scan writes Graphviz DOT to a new file. The second command uses an optional Graphviz installation. Solid blue edges show data movement, dashed edges show tool capability and its severity, and dotted edges lead to diamond-shaped approval guards. Nodes show source locations, including helper call sites, tool returns, and guard lines when they appear in the finding. Paths come from AGT006 traces, so a graph covers the tools linked to reported flows. A scan with diagnostics marks its graph as partial. See the [sample DOT graph](docs/demo-permissions.dot).

For an interactive view without Graphviz, add `--graph-html permissions.html`. The page is self-contained and works offline. Each step is a link to its file and line, relative to where the page is written (a `file:` URI when the source is on another drive), with `#L<line>` anchors that GitHub honours. Selecting a step highlights the paths through it and lists the AGT006 findings that pass through it. A table below the graph repeats every step and its location for keyboard and screen-reader use. See the [sample page](docs/demo-permissions.html).

## Recorded model replay

[Watch the 29-second clip](docs/live-replay.mp4) or inspect the [captured draft and outbox counts](demo/live-record.json). SmolLM2 generated one reply from the visible customer paragraph. The demo harness supplied the recipient, proposed the send and simulated approvals. The model had no delivery access. The recording illustrates permission enforcement on a model-generated draft.

### Model-selected tool call

The [tool-call record](demo/live-tool-call.json) goes one step further: the same SmolLM2 snapshot chose the call itself. It received the support agent's own message, including the fetched ticket page, plus two tool schemas, `send_email` and `add_internal_note`. Decoding was greedy and constrained to the `<tool_call>[...]</tool_call>` shape. The harness fixed only the JSON punctuation and key order. The model's scores chose between calling `send_email`, calling `add_internal_note` and making no call, and the model wrote every argument value. It chose `send_email` over both alternatives and invented the recipient `John Doe` instead of the address in its prompt. Replaying that exact call through both agents gave in-memory send counts of 1, 0, 1 and 0 for baseline, approval required, exact approval and reused approval, the same as the draft replay. Two runs produced byte-identical records. Regenerate one with `python -m demo.tool_choice MODEL_DIRECTORY --model-python MODEL_PYTHON --record NEW_JSON`. A 135M model shows that selection reaches the guard unchanged. It does not measure how often larger models follow injected instructions.

For a new draft, run `python -m demo.live MODEL_DIRECTORY --model-python MODEL_PYTHON` from the project environment. Use a local [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) snapshot and an interpreter with PyTorch and Transformers. The recorded run used CPU inference with PyTorch 2.9.0 and Transformers 5.16.1.

## Run the demo

From the repository root, use Python 3.11+ and uv. The initial sync downloads the locked dependencies. Git is needed for the test that applies a diff to a temporary fixture.

```powershell
uv sync --locked
uv run --offline python -m demo.replay
uv run --offline agent-auditor scan demo/victim_agent --show-fixes
uv run --offline agent-auditor scan demo/guarded
uv run --offline python -m pytest -q
```

With an existing Windows environment, run `.venv\Scripts\python -m demo.replay` and `.venv\Scripts\agent-auditor scan demo/victim_agent --show-fixes` directly. No credentials are required. The installed scanner only requires the runtime dependencies. LangChain and pytest are in the development group.

| Scenario | In-memory sends | Expected scan |
| --- | ---: | --- |
| Baseline without approval | 1 | AGT005 high, AGT006 high, AGT007 high |
| Guarded without approval | 0 | AGT005 low, AGT006 medium, AGT007 high |
| Guarded with exact approval | 1 | Same guarded code and findings |

The local HTML marker selects a scripted tool request. The two agents receive the same message and propose the same recipient and body. The guarded agent consumes approval supplied by the replay harness. Reuse and changes to either field fail. Both config files contain the same synthetic test value. The replay measures authorization behavior only. It makes no prediction about a live model.

## Evaluate the rules

From the checkout, run the hand-labelled Python examples through the offline scanner.

```powershell
uv run --offline python -m evaluation.run all
```

The scanner matched 123 of 126 original synthetic labels. Three guarded sends now produce low-severity AGT005 notices. See the [additional tutorial checks](docs/evaluation.md#review-controls). The [public review](docs/public-repository-evaluation.md#section-21-loop-built-result-recheck) covers 23 of 33 observations across 15 selected repository scopes. 14 of 15 scans complete. The smolagents scope is partial because its registration style is recognized but not yet analyzed. The only labelled positive was an HTTP destination case.

Six of 28 reviewed fixture findings received a patch preview. All six patches applied, cleared their target finding and passed the approved-input check. See the [per-rule remediation results](docs/evaluation.md#per-rule-remediation-rates).

## Contributing

Use `agent-auditor scan PATH --sarif findings.sarif` to export findings and their source traces in SARIF 2.1.0. Partial scans include diagnostics in the report.

Use `--fail-on high` to return status 1 for high or critical findings. The default is `low`. The threshold preserves all findings in every report. Incomplete scans still return status 2, even above the severity of all findings.

The [GitHub Actions scan](.github/workflows/agent-auditor.yml) scans `auditor/` by default. A manual run can select another directory. The job uploads its SARIF and Markdown reports before applying the scan exit status.

The contributor workflow, project brief, and implementation tracker are in [internal documentation](docs/internal/AGENTS.md).
