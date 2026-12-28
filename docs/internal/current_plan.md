# Current plan

Snapshot from the 2026-12-27 audit, refreshed 2026-12-28. Steps 1 to 3 are done: the `audit-follow-up` work (A1 to A9) is on `main` at `275e2f7` and all 580 tests pass. The frozen benchmarks still match the README. Work through the steps in order. Each step lists the checks that must pass before it is done. Record finished items in [tracker.md](tracker.md) and issues in [bugs.md](bugs.md).

## 1. Resolve the uncommitted AGT007 filter on `main`

`auditor/detectors/secrets.py` has an uncommitted `obvious_noise` filter. Compared with HEAD, it misses commented-out keys, 40-character hex tokens and any credential on the same line as a `data:image/` URI. `--strict-secrets` does not turn it off.

- [x] Removed the working-tree change from `main` and kept it in the stash "audit: uncommitted AGT007 obvious_noise filter".
- [ ] If false positives remain a concern, log the concrete examples in `bugs.md` first. Any later filter must:
  - skip only the matched token, never the whole line;
  - keep comment lines;
  - turn off under `--strict-secrets`.
- **Check:** the full suite passes. A commented key, a 40-hex token and a key on a `data:image` line are each still reported.

## 2. Bring over the useful parts of `review-improvements`

The branch (`038f595`, one WIP commit) passes all tests and leaves every benchmark unchanged. It also hides real findings (see section 3). Port only the items below onto a fresh branch from `main`, one commit per item, each with a positive case and a negative control.

- [x] 2.1 `node -e` / `--eval` as an interpreter flag for AGT001.
- [x] 2.2 `Path.unlink()` as a file write. Check that `os.unlink` still reaches AGT005 with its path operand, not the `os` receiver.
- [x] 2.3 `os.rename`, `os.makedirs` and `os.spawn*` as operations. Check operand positions and keyword binding.
- [x] 2.4 `yaml.load` / `yaml.unsafe_load` as deserialization. Exclude `yaml.safe_load` and `yaml.load(..., Loader=SafeLoader)`.
- [x] 2.5 `urllib.request.urlopen` as an external content source, and BeautifulSoup passing through its input's source.
- [x] 2.6 Read `.mcp.json` and `claude_desktop_config.json` as MCP configurations.
- [x] 2.7 Scan `.yml`, `.yaml` and `.envrc` for credentials. Update the README list of scanned files and the skipped-path tests.
- **Check for each item:** the full suite passes. `evaluation.run all`, `evaluation.real --omit-timing`, `evaluation.patched` and `evaluation.historical` produce identical output to `main`, or every change is a documented gain.
- **Result:** done with one commit per item and now on `main`. All 543 tests passed after 2.7 and all 580 after 2.8. All four evaluation outputs are identical to the pre-audit `main` after every item.
- [x] 2.8 (A9, found during 2.7) Report unquoted `KEY=value` and `export KEY=value` credentials in `.env`, `.env.*` and `.envrc`. detect-secrets only reports quoted values there. See [bugs.md](bugs.md#unquoted-env-values-were-not-reported). Check keyword names, `${NAME}` references, empty values, placeholders and allowlist pragmas, with and without `--strict-secrets`.

## 3. Changes from the branch to leave out

Each of these suppresses a real finding or guesses from a variable name. Do not port them without a redesign and controls:

- `isalnum` / `isalpha` guards marking a command as safe: `"reboot"` passes.
- `shlex.quote` on the whole command: the input still selects the program.
- `is_relative_to` without `resolve()`: `BASE / "../etc"` passes the lexical check.
- URL keywords (`search`, `query`, `tavily`) treated as read-only POSTs.
- Sources guessed from names containing `loader`, `mail` or `imap`.
- `try/except` around `bind()` and the `hasattr` guard: unresolved analysis must emit a diagnostic and status 2, not go silent.
- Looser config validation for `send_functions` and `trusted_stores`.
- The `localhost`, `127.0.0.1`, `ollama` and comment-line secret filters.

Step 2 is on `main`. `review-improvements` was tagged `archive/review-improvements` and the branch deleted.

## 4. Tracker section 20: product polish and release

- [x] 4.1 Interactive permission-graph navigation. Check that each node links to the correct trace location. Done with `--graph-html`; see the tracker verification log.
- [x] 4.2 Record a model-selected tool call through the isolated demo outbox. Check approval counts as in section 14. Recorded in `demo/live-tool-call.json` with counts 1, 0, 1, 0.
- [x] 4.3 Refresh the pitch deck with the verified benchmark figures only.
- [x] 4.4 Push the release commits. Check that the hosted matrix (Python 3.11–3.15, Windows and Linux) passes and that the uploaded SARIF and Markdown artifacts validate.
- [x] 4.5 Write versioned release notes. Build the wheel and check a clean install outside the checkout.

## 5. Open issues (from `bugs.md`)

- [x] AGT003 through inherited path resolvers. All three section 19 observations are unsupported (`auditor/detectors/local_methods.py`). Keep the frozen support matrix intact. Done: visible bases resolve, unresolved bases stay conservative, both pinned positives are reported. See the [addendum](../../evaluation/patched_review.md#addendum-inherited-path-resolvers-unscored).
- [x] Loop-built Deep Agents results now trace (21.2a). The Deep Agents scope completes.
- [x] Runtime MCP tool list in the LangChain scope resolves through its static FastMCP factory (21.2b). All 15 public scopes complete. Client-based discovery stays partial by design.
- [x] AGT005 low-severity approval notices: keep the frozen labels and report 123 of 126 (maintainer decision, 2026-12-29). Three cases are affected: one held-out and two fresh.

## 6. Deferred decisions

- [ ] Assess TypeScript and browser-extension scope separately.
- [ ] Decide whether LLM-assisted fix suggestions or more fixture-only verification belong in a later release.

## Notes

- `tests/test_real_evaluation.py` and `tests/test_patched.py` skip unless `.uv-cache/real-repos` and the offline wheels are present. Run them with the cache before any release claim.
- Re-run all four evaluation commands after every scanner change. Today the branch and `main` produce identical output, so any difference is a real effect.
