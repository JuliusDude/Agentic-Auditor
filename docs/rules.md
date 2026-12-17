# Supported rules

The scanner parses Python source without importing it. A complete run means that the supported checks finished. Dynamic behavior, unfamiliar APIs and other unsupported syntax can still lead to missed findings.

## Implementation workflow

The model must read [context.md](../context.md), [bugs.md](../bugs.md), and [tracker.md](../tracker.md) at the start of a work session or when resuming an interrupted task. The context summarizes the project and where to resume. The issue log points to known problem areas. The tracker records the work order and verification required for each item.

1. Select the first unchecked item whose prerequisites are complete. Work on one checklist item at a time. Follow any scope or priority change requested by the user and record it in the tracker.
2. If a problem is too large to implement and verify in one pass, split it into smaller checklist items before writing code. Give each item a clear result and a test or observable completion check.
3. When additional work is discovered, insert it into the tracker under the appropriate milestone. Put prerequisites before the tasks that depend on them. Update existing entries when their scope changes and keep completed entries with their verification notes.
4. Before starting the next item, run the checks for the current item and review the results. For code changes, run focused regression tests and the full suite with `uv run --offline python -m pytest -q`. For evaluation, documentation, or release work, verify the corresponding output and run any regression tests affected by the change.
5. Check off the item only after the expected result is verified. Record the command or check and the outcome beside the item or under **Verification log** in the tracker. If a check fails, fix the issue and rerun it. If a blocker persists, leave the item unchecked, record what failed, and pause dependent items. An independent item can proceed after the blocker is recorded.
6. Maintain `context.md` after completing a task, making a decision that affects later work, or pausing with an open blocker. Keep it short and current. Include the current milestone, relevant decisions, the latest verified result, and the next tracker item or blocker. Keep detailed checklists and test logs in the tracker.
7. Check `bugs.md` for existing reports and file pointers before searching broadly. Add newly discovered bugs and update entries when evidence, scope, or status changes. Record the expected and observed behavior, reproduction steps or evidence, affected files or symbols, and the linked tracker item. Keep resolved entries with their verification so the next model can recognize a regression.
8. After the checks pass, commit each coherent, independently reviewable change before starting the next task. Review the staged diff and include only files or hunks that belong to that change, along with its relevant tests and documentation updates. Use a descriptive Git commit message. Leave a failing or incomplete task unchecked and record its blocker.

## AGT005 · Unapproved outbound send

Look for a same-file function registered in a literal list or tuple passed to `create_agent`, including a list assigned to a local name. Match direct calls to `outbox.send`, `mailer.send`, `smtp.sendmail` and `smtp.send_message` in an expression or return statement. A name match does not establish the runtime type of the sender.

The supported guard is an immediate rejection when `approvals.consume(recipient, body)` fails, before `outbox.send(recipient, body)`. The demo supplies a trusted single-use store outside the tool. The scanner recognizes its syntax and assumes that contract. Review the store implementation and bindings independently. A model-controlled confirmation flag does not qualify.

The review-only preview targets the demo's exact direct send and surrounding parameter names. The scanner reparses the proposed text and emits a zero-context unified diff to avoid exposing adjacent source lines. A failed secret scan or a credential finding in the same file suppresses the preview. Review the diff before using it. Only the acceptance test applies it to a copy, using Git's `--unidiff-zero` option.

## AGT006 · External content reaches an agent with a send tool

Trace `requests.get` input through straight-line assignments, text access, f-strings and message dictionaries into the same agent's `invoke` call. The five trace entries describe the source, message, invocation, registration and send operation. The last two indicate capability. Static analysis cannot determine whether the model requested the action.

The severity is high for an unguarded send and medium for the recognized approval pattern. The flow remains visible with delimiters or a guard. Removing the tool from the receiving agent breaks the link. [Separate agents](../tests/fixtures/separate_agents.py) illustrate why merely sharing a module is insufficient.

## AGT007 · Suspected local credential

Use the pinned detect-secrets line processor with verification disabled. Report the file and one-based line once per match location. Omit the matched value. Local presence provides no evidence of commit history or credential validity. The demo's synthetic config deliberately exercises this rule.

## Coverage limits

The rules use names and syntax, without runtime type resolution. They do not model arbitrary helpers, aliases, mutations, branch conditions, asynchronous invocation, cross-file data flow, other SDKs, or all possible credential formats. Some unsupported registrations and nested sends produce explicit diagnostics. Other unsupported patterns may be silent. The results are review leads, not proof of exploitability or safety.
