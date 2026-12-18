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


@pytest.mark.parametrize("root", ["/", "/workspace/..", "C:\\", "d:/", r"\\host\share", "/./"])
def test_filesystem_volume_roots(tmp_path, root):
    result = configured(tmp_path, {
        "command": "npx.cmd",
        "args": ["-y", "@modelcontextprotocol/server-filesystem@1.0.0", "/work", root],
    })
    finding, = result.findings
    assert (finding.rule_id, finding.severity, finding.line) == ("AGT009", "high", 4)


@pytest.mark.parametrize("args", [
    ["/workspace"], [r"C:\workspace"], [r"\\host\share\work"], ["C:"], [], ["$ROOT"],
])
def test_restricted_or_unknown_root(tmp_path, args):
    assert configured(tmp_path, {"command": "mcp-server-filesystem", "args": args}).exit_code == 0
