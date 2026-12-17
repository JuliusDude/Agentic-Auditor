# Project Doc: Agentic Auditor (working title)

A linter for agent security: it finds where untrusted content can reach an LLM that holds dangerous tools, then proposes the fix. This is the working document for the team. Edit freely.

## 1. Problem and goal

Developers give LLM agents powerful tools (shell, email, file access, HTTP) while feeding them untrusted content (web pages, issues, emails, retrieved documents). Existing tools don’t flag this combination: secret scanners know nothing about agents, generic SAST doesn’t treat prompts as sinks, and prompt-injection defenses mostly run at runtime.

**Goal:** a shift-left tool that detects risky source → LLM → tool paths, explains them, and generates a reviewable patch.

**Honest claim:** we don’t prevent prompt injection. We reduce blast radius and catch risky designs early.

## 2. How it works

The core idea is taint analysis for agents: **untrusted source → LLM → dangerous sink**.

1. **Walk** the target repo and collect Python files and config files (`mcp.json`, `.env`, etc.).
2. **Detect** with three detectors (below), each emitting `Finding` objects.
3. **Verify** (stretch for MVP): generate a proof-of-concept payload and run it against the victim agent to mark a finding as *confirmed exploitable*.
4. **Fix** by generating a patch from templates, with the LLM only adapting the template to the user’s code.
5. **Report** to the terminal, Markdown, and later SARIF / GitHub Action.

### Finding schema

Every detector, fixer, and reporter shares one schema so new surfaces plug in easily.

| Field | Meaning |
| --- | --- |
| `rule_id` | Stable ID, e.g. `AGT001` |
| `severity` | critical / high / medium / low |
| `file`, `line` | Location of the issue |
| `evidence` | Code snippet or path that triggered it |
| `explanation` | Plain-language source → LLM → sink description |
| `suggested_fix` | Diff or patch text |
| `verified` | Optional: confirmed exploitable by replay |

## 2.1 Detectors

**Secrets**

- Reuse existing rulesets (gitleaks or detect-secrets) rather than writing our own.
- Add agent-specific checks: committed `.env`, keys in MCP configs, keys in system prompts.

**Unsafe tool definitions** (most deterministic, built with AST)

- Model-supplied args flowing into `subprocess`, `os.system`, `eval`, `exec`
- SQL built by string formatting
- Arbitrary file read/write with no path restriction
- HTTP requests to model-chosen URLs (SSRF and exfiltration)
- Destructive actions with no confirmation or allowlist
- Overbroad descriptions such as “run any command”

**Injection-prone flows** (heuristic)

- Sources: web loaders, `requests.get`, email/issue/PR fetchers, RAG retrieval, user-uploaded files
- Sink: prompt construction (f-strings, `.format`, message appends) in an agent with registered tools
- Flag when the source reaches the prompt with no delimiting, sanitization, or tool-permission scoping

Be upfront that flow detection is heuristic: high-signal findings, not full soundness.

## 2.2 Where the LLM is used

- **Deterministic:** all detection. Reliable, fast, demo-safe.
- **LLM:** triaging false positives (“is this reachable?”) and adapting fix templates to the user’s code.
- **Rule:** always show the diff, never auto-apply.

## 3. MVP scope

**In scope**

- CLI scanner for **Python** only
- Three detectors above
- Template-based fixes: allowlist wrapper, `shell=False` with arg list, delimiter-wrapped untrusted content, confirmation step for destructive tools
- Terminal and Markdown reports
- Victim agent, poisoned page, and before/after attack replay

**Stretch (in priority order)**

1. Agent permission graph (sources → LLM → tools, red edges for risk)
2. Exploit verification
3. GitHub Action + SARIF output
4. Scan stats across 5 to 10 real open-source agent repos
5. MCP / TypeScript rules
6. Browser extension for hidden text (white-on-white, zero-width characters, HTML comments)

**Out of scope for now:** runtime guardrails, multi-language support, auto-applying fixes.

## 4. Demo plan (3 minutes)

1. **Victim agent:** a realistic support bot that reads tickets or web pages and has a `send_email` or `run_shell` tool.
2. **Attack:** a poisoned page with hidden instructions makes it leak a fake secret or run a command.
3. **Run the auditor:** 3 or 4 findings, sorted by severity, with line numbers and the source → sink path.
4. **Apply the suggested fix** and show the diff.
5. **Replay the attack:** it now fails.

Build the victim agent and poisoned page **first**, since they define what the detectors must catch. Record a backup video.

## 5. Suggested repo layout

```
agent-auditor/
  auditor/
    cli.py            # entry point
    walker.py         # file discovery
    finding.py        # Finding schema
    detectors/
      secrets.py
      tools.py        # AST-based tool risks
      flows.py        # injection-flow heuristic
    fixes/
      templates/      # allowlist, shell=False, quarantine, confirm
      generator.py    # LLM adapts templates
    reporters/
      terminal.py
      markdown.py
      sarif.py        # stretch
  demo/
    victim_agent/     # intentionally vulnerable
    poisoned_page/    # attack payloads
    replay.py         # before/after attack runner
  docs/rules.md       # AGT001... rule documentation
  README.md
```

## 6. Timeline (assuming 24 to 36 hours)

| Phase | Work |
| --- | --- |
| 0-3h | Victim agent, poisoned page, `Finding` schema, CLI skeleton |
| 3-10h | Secrets detector (wrapping an existing tool) + tool-definition detector |
| 10-18h | Injection-flow heuristic + terminal/Markdown report |
| 18-26h | Fix generator (templates + LLM adaptation), diff output |
| 26-32h | Demo polish, README, optional SARIF / GitHub Action |
| Final stretch | Extension or extra stretch items only if everything above is solid |

## 7. Task split (fill in)

| Area | Owner | Status |
| --- | --- | --- |
| Victim agent + poisoned page + replay | TBD | Not started |
| Tool-definition detector (AST) | TBD | Not started |
| Secrets detector | TBD | Not started |
| Injection-flow detector | TBD | Not started |
| Fix templates + generator | TBD | Not started |
| Reporters + CLI | TBD | Not started |
| Permission graph / stretch items | TBD | Not started |
| Demo script, README, backup video | TBD | Not started |

## 8. Risks and mitigations

- **False positives:** prefer fewer, well-explained findings; add exploit verification; scale severity by tool capability.
- **Language sprawl:** Python only for the demo.
- **Scope creep:** treat the extension and MCP support as bonuses.
- **Contrived demo:** make the victim agent realistic.
- **LLM patches that look right but aren’t:** use templates first, and re-run the attack after patching.

## 9. Open decisions

- Target language and framework: Python with which SDK (OpenAI, Anthropic, LangChain)?
- Hackathon length and team size?
- Final name and tagline (ideas: AgentLint, TaintGuard)?
- Which two or three differentiators do we commit to: exploit verification, before/after replay, permission graph?
- Which real-world incident or published exploit do we cite in the pitch?

## 10. Rule catalog (starter)

| ID | Rule |
| --- | --- |
| AGT001 | Tool passes model-controlled args to shell or `eval` |
| AGT002 | Tool builds SQL with string formatting |
| AGT003 | Tool reads or writes model-chosen file paths without restriction |
| AGT004 | Tool makes HTTP requests to model-chosen URLs |
| AGT005 | Destructive tool has no confirmation or allowlist |
| AGT006 | Untrusted content concatenated into a prompt of an agent with tools |
| AGT007 | Secret committed in code, config, or prompt |
