# Agentic Auditor

```text
Complete | Files scanned: 2 | Excluded entries: 0 | Findings: 3
Coverage: registered Python tools, LangChain message flows and local credentials (AGT001-007)

AGT007  HIGH  mcp.json:5
  Possible credential [REDACTED] (medium confidence)
  A credential pattern appears in a local file.
  Review: Remove embedded credentials and rotate any exposed values.

AGT005  HIGH  support.py:11
  Registered tool: Outbound send (medium confidence)
  No recognized independent approval check precedes this send.
  Review: Require a trusted one-time approval for the exact recipient and body.
  Preview only. Review the policy and behavior change before applying.
--- a/support.py
+++ b/support.py
@@ -10,0 +11,2 @@
+        if not approvals.consume(recipient, body):
+            return "Approval required"

AGT006  HIGH  support.py:17
  External content reaches a tool-enabled agent (medium confidence)
  Available capability: Outbound send. Review the operation in AGT005.
    support.py:15  External page text
    support.py:16  Message content
    support.py:17  Input to support_agent
    support.py:14  support_agent has send_email
    support.py:11  Outbound send
  Review: Remove unnecessary tools or enforce authorization outside the model.
```
