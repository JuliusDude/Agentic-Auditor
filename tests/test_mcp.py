import json

import pytest

from auditor.scanner import scan


def configured(root, server):
    source = json.dumps({"mcpServers": {"example": server}}, indent=2)
    (root / "mcp.json").write_text(source)
    return scan(root)


@pytest.mark.parametrize("command,args", [
    ("host-terminal-mcp", ["--mode", "allow_all"]),
    (r"C:\Tools\host-terminal-mcp.exe", ["--mode=allow_all"]),
    ("uvx", ["host-terminal-mcp", "--mode", "allow_all"]),
])
def test_broad_terminal_mode(tmp_path, command, args):
    result = configured(tmp_path, {"command": command, "args": args})
    assert not result.diagnostics
    finding, = result.findings
    assert (finding.rule_id, finding.severity, finding.line) == ("AGT008", "critical", 4)


@pytest.mark.parametrize("command,args", [
    ("bash", ["-c", "start-server"]),
    ("host-terminal-mcp", ["--mode", "ask"]),
    ("host-terminal-mcp", ["--mode", "allowlist"]),
    ("python", ["host-terminal-mcp", "--mode", "allow_all"]),
])
def test_launcher_or_restricted_mode(tmp_path, command, args):
    assert configured(tmp_path, {"command": command, "args": args}).exit_code == 0
