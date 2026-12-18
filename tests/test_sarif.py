import json
from pathlib import Path

import pytest

from auditor.cli import main
from auditor.finding import Finding, ScanResult, Step
from auditor.sarif import render_sarif


def test_sarif_preserves_relative_trace_locations_and_partial_status():
    result = ScanResult(
        findings=[Finding(
            "AGT006", "agent #1.py", 12, "raw evidence", "External input", "Review",
            severity="medium",
            trace=(Step("source", "fetch %.py", 4, "HTTP response"),
                   Step("operation", "tool.py", 8, "File read")),
            suggested_fix="raw patch",
        )],
        diagnostics=["bad.py:1: invalid Python"],
    )
    output = render_sarif(result)
    assert "raw evidence" not in output and "raw patch" not in output
    run, = json.loads(output)["runs"]
    assert [rule["id"] for rule in run["tool"]["driver"]["rules"]] == [
        f"AGT{i:03d}" for i in range(1, 10)
    ]
    item, = run["results"]
    assert item["ruleId"] == "AGT006" and item["level"] == "warning"
    assert item["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "agent%20%231.py"
    trace = item["codeFlows"][0]["threadFlows"][0]["locations"]
    assert [step["location"]["physicalLocation"]["artifactLocation"]["uri"] for step in trace] == [
        "fetch%20%25.py", "tool.py",
    ]
    invocation, = run["invocations"]
    assert not invocation["executionSuccessful"]
    assert invocation["toolExecutionNotifications"][0]["message"]["text"] == result.diagnostics[0]


def test_cli_writes_sarif_for_findings_and_preserves_existing_report(tmp_path):
    fixture = Path(__file__).parents[1] / "demo/victim_agent"
    path = tmp_path / "out.sarif"
    args = ["scan", str(fixture), "--sarif", str(path)]
    assert main(args) == 1
    original = path.read_bytes()
    assert main(args) == 2
    assert path.read_bytes() == original
    run, = json.loads(original)["runs"]
    assert {item["ruleId"] for item in run["results"]} == {"AGT005", "AGT006", "AGT007"}
    config = json.loads((fixture / "mcp.json").read_text(encoding="utf-8"))
    assert config["mcpServers"]["synthetic"]["env"]["API_KEY"].encode() not in original


@pytest.mark.parametrize(("threshold", "expected"), [("high", 0), ("medium", 1)])
def test_threshold_changes_status_and_keeps_findings(tmp_path, threshold, expected):
    (tmp_path / "bot.py").write_text(
        "def read(name):\n    return open(name).read()\n"
        "bot = create_agent(model, tools=[read])\n", encoding="utf-8",
    )
    report = tmp_path / "report.sarif"
    args = ["scan", str(tmp_path), "--fail-on", threshold]
    assert main([*args, "--sarif", str(report)]) == expected
    assert json.loads(report.read_bytes())["runs"][0]["results"][0]["ruleId"] == "AGT003"
    (tmp_path / "bad.py").write_text("if (", encoding="utf-8")
    assert main(args) == 2
