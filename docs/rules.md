# Supported rules

The scanner parses Python source without importing it. A complete run means that the supported checks finished. Dynamic behavior, unfamiliar APIs and other unsupported syntax can still lead to missed findings.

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
