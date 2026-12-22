"""SARIF 2.1.0 export for findings and their source traces."""

import json
from urllib.parse import quote

from .finding import ScanResult


SCHEMA = "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"
RULES = {
    "AGT001": "Model-controlled command or code execution",
    "AGT002": "Model-controlled SQL statement",
    "AGT003": "Model-selected file path",
    "AGT004": "Model-controlled HTTP destination",
    "AGT005": "Unapproved privileged operation",
    "AGT006": "External content reaches an agent with a risky capability",
    "AGT007": "Suspected local credential",
    "AGT008": "Broad MCP shell access",
    "AGT009": "Broad MCP filesystem access",
}
LEVELS = {"critical": "error", "high": "error", "medium": "warning", "low": "note"}


def location(file, line):
    return {"physicalLocation": {
        "artifactLocation": {"uri": quote(file)},
        "region": {"startLine": line},
    }}


def render_sarif(result: ScanResult) -> str:
    results = []
    for finding in result.findings:
        entry = {
            "ruleId": finding.rule_id,
            "level": LEVELS[finding.severity],
            "message": {"text": finding.explanation + " " + finding.guidance},
            "locations": [location(finding.file, finding.line)],
            "properties": {"severity": finding.severity, "confidence": finding.confidence},
        }
        if finding.trace:
            steps = []
            for step in finding.trace:
                step_location = location(step.file, step.line)
                step_location["message"] = {"text": step.label}
                steps.append({"location": step_location, "kinds": [step.kind]})
            entry["codeFlows"] = [{"threadFlows": [{"locations": steps}]}]
        results.append(entry)

    invocation = {"executionSuccessful": not result.diagnostics}
    if result.skipped:
        invocation["properties"] = {"skippedPaths": result.skipped}
    if result.diagnostics:
        invocation["toolExecutionNotifications"] = [
            {"level": "warning", "message": {"text": message}}
            for message in result.diagnostics
        ]
    log = {
        "$schema": SCHEMA,
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "Agentic Auditor",
                "rules": [{"id": rule, "shortDescription": {"text": name}}
                          for rule, name in RULES.items()],
            }},
            "invocations": [invocation],
            "results": results,
        }],
    }
    return json.dumps(log, indent=2) + "\n"
