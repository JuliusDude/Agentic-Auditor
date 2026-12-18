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


@pytest.mark.parametrize("args", [
    ["--token", "abcd123"], ["--api-key=abcd123"], ["--header", "Authorization: Bearer abcd123"],
])
def test_argument_credentials(tmp_path, args):
    result = configured(tmp_path, {"args": args})
    finding, = result.findings
    assert finding.rule_id == "AGT007"
    assert "abcd123" not in repr(result)


@pytest.mark.parametrize("ref", ["$TOKEN", "%SERVICE_TOKEN%", "$"+"{env:SERVICE_TOKEN}", "$"+"{TOKEN}"])
def test_runtime_references_are_quiet(tmp_path, ref):
    assert configured(tmp_path, {"env": {"API_KEY": ref}, "args": ["--token", ref]}).exit_code == 0


def test_one_credential_alert_per_physical_line(tmp_path):
    data = {"servers": {"one": {"env": {"DB_PASSWORD": "abc123", "API_KEY": "aB3z9Y2qK8sN"},
                                "args": ["--token", "abc123"], "disabled": True}}}
    (tmp_path / "mcp.json").write_text(json.dumps(data))
    assert [(f.rule_id, f.line) for f in scan(tmp_path).findings] == [("AGT007", 1)]


@pytest.mark.parametrize("malformed, expected", [
    ('{\n"mcpServers": }', "mcp.json:2: invalid MCP JSON"),
    ('{"servers": {}, "servers": {}}', "mcp.json: invalid or ambiguous MCP JSON"),
    ('{"value": NaN}', "mcp.json: invalid or ambiguous MCP JSON"),
    ('[]', "mcp.json: invalid or ambiguous MCP JSON"),
])
def test_invalid_mcp_retains_other_findings(tmp_path, malformed, expected):
    (tmp_path / "mcp.json").write_text(malformed)
    (tmp_path / "tool.py").write_text("def read(x): return open(x)\nbot = create_agent(model, tools=[read])")
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert result.diagnostics == [expected]
    assert [f.rule_id for f in result.findings] == ["AGT003"]
