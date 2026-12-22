from .finding import ScanResult
from .sarif import RULES


COVERAGE = ("Registered and standalone Python tools, supported LangChain, OpenAI, Pydantic AI, "
            "LangGraph and Deep Agents flows, credentials, FastMCP tools and MCP configurations "
            f"({min(RULES)}-{max(RULES)})")


def render(result: ScanResult, *, markdown=False, show_fixes=False) -> str:
    status = "Incomplete" if result.diagnostics else "Complete"
    lines = [
        f"{status} | Files scanned: {result.scanned} | Excluded entries: {result.excluded} "
        f"| Findings: {len(result.findings)}",
        f"Coverage: {COVERAGE}",
    ]
    lines.extend(f"Skipped: {path}" for path in result.skipped)
    for finding in result.findings:
        lines.extend([
            "",
            f"{finding.rule_id}  {finding.severity.upper()}  {finding.file}:{finding.line}",
            f"  {finding.evidence} ({finding.confidence} confidence)",
            f"  {finding.explanation}",
        ])
        lines.extend(f"    {step.file}:{step.line}  {step.label}" for step in finding.trace)
        lines.append(f"  Review: {finding.guidance}")
        if show_fixes and finding.suggested_fix:
            lines.append("  Preview only. Review the policy and behavior change before applying.")
            lines.extend(finding.suggested_fix.splitlines())
    lines.extend(f"Warning: {message}" for message in result.diagnostics)
    # Escape path/control characters before joining trusted report lines.
    text = "\n".join("".join(c if c.isprintable() else ascii(c)[1:-1]
                             for c in line) for line in lines)
    if markdown:
        return "# Agentic Auditor\n\n```text\n" + text.replace("`", "\\x60") + "\n```\n"
    return text + "\n"
