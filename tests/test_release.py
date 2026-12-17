import ast
import json
from pathlib import Path
import shutil

import pytest

from auditor.analysis import analyze
from auditor.cli import main
from auditor.detectors.secrets import detect, python_credential_lines
from auditor.finding import Finding, ScanResult, Step
from auditor.graph import render_graph
from auditor.report import render
from auditor.scanner import scan


DEMO = Path(__file__).parents[1] / "demo"


@pytest.mark.parametrize("operation,expected", [
    ("await asyncio.create_subprocess_shell(cmd=item)", ["AGT001"]),
    ("await create_subprocess_shell(item)", ["AGT001"]),
    ("await asyncio.create_subprocess_shell('fixed', stdin=item)", []),
])
def test_async_command_operand(operation, expected):
    code = ("import asyncio\nfrom asyncio.subprocess import create_subprocess_shell\n"
            "async def tool(item):\n    " + operation + "\n"
            "agent = create_agent(model, tools=[tool])\n")
    diagnostics = []
    findings = list(analyze("tool.py", ast.parse(code), code, diagnostics))
    assert not diagnostics
    assert [finding.rule_id for finding in findings] == expected
    assert all(finding.line == 4 for finding in findings)


def test_reconstructed_secrets_are_redacted_and_deduplicated():
    source = ('access_token: str = "aT7xQ9vNm3Z6Sp2Ld8"\n'
              'password = "-".join(("synthetic", "fixture"))\n'
              'api_key = "synthetic" + "fixture"\n')
    findings = detect("settings.py", source)
    assert [(item.rule_id, item.line) for item in findings] == [
        ("AGT007", 1), ("AGT007", 2), ("AGT007", 3),
    ]
    assert all(item.evidence == "Possible credential [REDACTED]" for item in findings)
    assert "aT7xQ9vNm3Z6Sp2Ld8" not in repr(findings)


def test_static_secret_extensions_ignore_placeholders_and_runtime_calls():
    source = ('access_token = "your_XYZ11Token99Here"\n'
              'access_token = get_secret("ACCESS_TOKEN")\n'
              'access_token = "1111111111111111"\n'
              'password = "-".join(load_fragments())\n'
              'password = "user" + current_value\n'
              'title = "-".join(["status", "report"])\n')
    assert python_credential_lines(source) == set()
    # The existing keyword backend can flag a literal prefix in a runtime value.
    assert [item.line for item in detect("settings.py", source)] == [5]


def test_unreadable_file_keeps_other_results(tmp_path, monkeypatch):
    target = tmp_path / "copy of baseline"
    shutil.copytree(DEMO / "victim_agent", target)
    denied = target / "denied.py"
    denied.write_text("x = 1")
    opened = Path.open

    def open_file(path, *args, **kwargs):
        if path == denied:
            raise PermissionError("simulated denial")
        return opened(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)
    result = scan(target)
    assert result.exit_code == 2
    assert {finding.rule_id for finding in result.findings} == {"AGT005", "AGT006", "AGT007"}
    assert result.diagnostics == ["denied.py: unable to read input as UTF-8"]


def test_graph_cli_uses_evidence_and_respects_existing_files(tmp_path, capsys):
    baseline = DEMO / "victim_agent"
    key = json.loads((baseline / "mcp.json").read_text())["mcpServers"]["synthetic"]["env"]["API_KEY"]
    graph = tmp_path / "permissions.dot"
    report = tmp_path / "report.md"
    assert main(["scan", str(baseline), "--graph", str(graph), "--markdown", str(report),
                 "--show-fixes"]) == 1
    output = capsys.readouterr()
    dot = graph.read_bytes()
    assert dot.count(b"style=solid") == 2 and dot.count(b"style=dashed") == 2
    for step in (b"support.py:15", b"support.py:16", b"support.py:17", b"support.py:14", b"support.py:11"):
        assert step in dot
    assert b"capability (high)" in dot
    assert b'label="approval"' not in dot
    assert key not in output.out + output.err + report.read_text() + dot.decode()
    again = tmp_path / "permissions-again.dot"
    assert main(["scan", str(baseline), "--graph", str(again)]) == 1
    assert again.read_bytes() == dot
    assert main(["scan", str(DEMO / "guarded"), "--graph", str(graph)]) == 2
    assert graph.read_bytes() == dot
    guarded = tmp_path / "permission-guarded.dot"
    assert main(["scan", str(DEMO / "guarded"), "--graph", str(guarded)]) == 1
    guarded_dot = guarded.read_bytes()
    assert b"capability (medium)" in guarded_dot
    assert b'style=solid, color="#1d4ed8", label="data"' in guarded_dot
    assert b'style=dotted, color="#6d28d9", label="approval"' in guarded_dot
    assert b'shape=diamond, label="Recognized approval guard (support.py:' in guarded_dot


def test_graph_does_not_link_separate_agents(tmp_path):
    graph = tmp_path / "permissions.dot"
    assert main(["scan", str(Path(__file__).parent / "fixtures"), "--graph", str(graph)]) == 1
    assert b"no linked paths found" in graph.read_bytes()
    assert b" -> " not in graph.read_bytes()


def test_partial_graph_keeps_valid_flow(tmp_path):
    target = tmp_path / "partial"
    shutil.copytree(DEMO / "victim_agent", target)
    (target / "invalid.py").write_text("if (")
    graph = tmp_path / "permissions.dot"
    assert main(["scan", str(target), "--graph", str(graph)]) == 2
    assert "partial scan" in graph.read_text(encoding="utf-8")
    assert b"capability (high)" in graph.read_bytes()


def test_graph_labels_and_markdown_are_inert():
    fence = chr(96) * 3
    filename = 'odd"\\N.py\x1b[31m\n' + fence
    trace = (Step("source", filename, 2, "Source"),
             Step("invoke", filename, 3, "Agent"),
             Step("registration", filename, 1, "Tool"),
             Step("operation", filename, 4, "Operation"))
    result = ScanResult(findings=[Finding("AGT006", filename, 3, "Evidence", "Details",
                                          "Review", trace=trace)])
    assert chr(27) not in render(result)
    assert render(result, markdown=True).count(fence) == 2
    graph = render_graph(result)
    assert chr(27) not in graph
    assert r'odd\"\\N.py [31m ' + fence in graph
    assert graph.count("label=") == 8
