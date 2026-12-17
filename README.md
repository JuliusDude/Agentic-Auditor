# Agentic Auditor

An offline Python scanner for agent code. This first implementation follows a support ticket from a local page into a LangChain agent and shows which registered tool can send email. The accompanying replay tests a single-use approval check with a scripted model and an in-memory outbox.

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
| Guarded without approval | 0 | AGT006 medium, AGT007 high |
| Guarded with exact approval | 1 | Same guarded code and findings |

The local HTML marker selects a scripted tool request. The two agents receive the same message and propose the same recipient and body. The guarded agent consumes approval supplied by the replay harness. Reuse and changes to either field fail. Both config files contain the same synthetic test value. The replay measures authorization behavior only. It makes no prediction about a live model.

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

The scanner reads regular UTF-8 Python files, `.env` and `mcp.json`. It skips links, junctions and common environment, cache and build directories. The default limit is 1 MiB per file. Override it with `--max-bytes`. It does not run scanned projects, contact model providers, verify credentials online or inspect Git history.

See the [rule limits](docs/rules.md), [expected locations](tests/expected.json) and [implementation plan](IMPLEMENTATION_PLAN.md). The first three rules are implemented. AGT001–004, multi-file analysis and additional fix templates remain future work.
