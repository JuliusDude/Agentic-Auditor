# Release notes

## 0.1.1 (2026-12-29)

Coverage fixes from the post-release open issues (tracker section 21). No rule or output format changed.

### Changes

- **Inherited tool methods.** `self.method(...)` calls in standalone tools resolve through base classes visible in the scan, in the same module or through local imports. A visible base method that returns a fixed path no longer produces an AGT003 false positive. Unresolved bases keep the conservative pass-through.
- **Loop-built tool results.** Tool-result tracing follows assignment-only `for` loops, list appends, `try` blocks whose branches all return, `chr(n)` join separators, and `markdownify` and `html2text`. Loops it cannot model still produce a partial diagnostic in Deep Agents tools.
- **MCPAdapter tool lists.** `langchain.mcp.MCPAdapter(factory())` resolves when the factory builds a FastMCP server with statically decorated tools. Any other factory shape keeps the runtime-discovery diagnostic.

### Verified results

| Check | Result |
| --- | --- |
| Local regression suite | 619 passed |
| Public repositories | 23 of 33 observations supported. All 15 scans now complete, up from 13. No new alerts. |
| Synthetic, patched and historical benchmarks | Unchanged from 0.1.0. The AGT005 notice labels stay frozen at 123 of 126 by maintainer decision. |
| Hosted CI | Ten-job matrix and scan workflow passed on the release commit |

### Known limits

The 0.1.0 limits still apply, except that inherited resolvers, loop-built Deep Agents results and the LangChain MCPAdapter example are no longer partial. Client-based MCP discovery (`MultiServerMCPClient`, `ClientSession`) stays partial. A post-release audit confirmed further detection gaps, including unrecognized registration styles and skipped code locations. Those are scheduled after this release.

## 0.1.0 (2026-12-28)

First versioned release of Agentic Auditor, an offline static scanner for Python AI agents. It reads source and configuration without importing or running the scanned project and reports how model-controlled input and external content reach privileged operations.

### Rules

| Rule | Checks | Default severity |
| --- | --- | --- |
| AGT001 | Model input controls a command, executable or evaluated code, including `node -e`/`--eval` and unsafe `yaml.load` | High |
| AGT002 | Tool input reaches a SQL statement | High |
| AGT003 | Tool input selects a file path, including `Path.unlink`, `os.rename`, `os.makedirs` and `os.mkdir` | Medium for reads, high for writes |
| AGT004 | Tool input or a recognized search result controls an HTTP destination | High |
| AGT005 | Sends, deletions and replacements without a recognized approval check | High, low for assumed send guards |
| AGT006 | External content reaches an agent with a flagged capability | High, or medium for reads and recognized guards |
| AGT007 | Possible credentials in Python, `.env`, `.env.*`, `.envrc`, YAML and MCP configuration, including unquoted dotenv values | High |
| AGT008 | MCP terminal server permits commands by default | Critical |
| AGT009 | MCP filesystem server exposes a volume or share root | High |

### Coverage

- LangChain agents and tools, the OpenAI Agents SDK, Pydantic AI, LangGraph `StateGraph`, Deep Agents subagents and static FastMCP tools.
- Standalone LangChain and CrewAI `BaseTool` classes, reported with registration unconfirmed.
- External content from HTTP responses, `urllib.request.urlopen` and BeautifulSoup, retrievers, email, PyGithub issues and pull requests, Streamlit uploads and supported tool results.
- Cross-file analysis through local imports, re-exports and configured source roots, with bounded helper calls.
- MCP configuration in `mcp.json`, `.mcp.json` and `claude_desktop_config.json`.
- Recognized but unsupported SDK entry points, dynamic graphs and runtime tool discovery produce diagnostics and exit status 2 rather than a silent clean result.

### Output

- Terminal and Markdown reports with source traces, skipped paths and diagnostics.
- SARIF 2.1.0 with stable rule identifiers, validated against the OASIS schema.
- Permission graph as Graphviz DOT, or with `--graph-html` as an offline HTML page whose steps link to their file and line. New in this release.
- Review-only fix previews for supported AGT001–005 cases with `--show-fixes`. The CLI never modifies scanned files.
- `--fail-on` severity gate and a GitHub Actions workflow that uploads reports before applying the scan status.

### Demos

- Support-agent replay with a scripted model and an in-memory outbox: 1, 0 and 1 sends for baseline, guarded and approved runs.
- SmolLM2-135M replays. One wrote the email body. In the other, new in this release, the model selected the `send_email` call itself under schema-constrained decoding. Both gave 1, 0, 1 and 0 sends for baseline, approval required, exact approval and reused approval. See [demo/live-tool-call.json](../demo/live-tool-call.json).

### Verified results

| Check | Result |
| --- | --- |
| Local regression suite | 592 passed (Windows, Python 3.13) |
| Synthetic labels | 123 of 126 matched. The three differences are low-severity AGT005 notices on guarded sends. |
| Public repositories | 23 of 33 observations supported across 15 pinned scopes. 13 scans complete, 2 partial. One labelled positive. [Details](public-repository-evaluation.md) |
| Patched releases | 10 of 17 observations supported, all 10 correct. [Details](../evaluation/patched_review.md) |
| Historical releases | 4 of 4 labelled locations matched |
| Remediation | 6 of 28 fixture findings received a preview. All six applied, cleared their target and kept the approved behaviour. [Details](evaluation.md#per-rule-remediation-rates) |
| Packaging | Wheel and sdist built with uv. The wheel installed into a fresh Python 3.13 environment and passed the installed-CLI check from outside the checkout. |
| Hosted CI | See [release validation](release-validation.md#release-010) |

### Install

```powershell
uv build --wheel
uv pip install dist/agentic_auditor-0.1.0-py3-none-any.whl
agent-auditor scan PATH --fail-on high --sarif findings.sarif --graph-html permissions.html
```

Requires Python 3.11 or newer. The only runtime dependency is `detect-secrets==1.5.0`.

### Known limits

- A clean scan does not establish that code is safe. Unsupported frameworks, dynamic dispatch and runtime configuration can hide operations. Check diagnostics and skipped paths.
- AGT003 does not follow inherited path resolvers. The three section 19 observations remain unsupported.
- Runtime MCP tool lists and loop-built Deep Agents results remain partial.
- Python only. TypeScript and browser extensions are out of scope.
- The model replays show that an approval guard holds regardless of what the model proposes. They do not measure how often models follow injected instructions.
