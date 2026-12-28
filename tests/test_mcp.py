import json

import pytest

from auditor.cli import main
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


@pytest.mark.parametrize("broken", [False, True])
def test_mcp_cli_never_echoes_values(tmp_path, capsys, broken):
    secret = "fixtureA71pQ8xZ9"
    target = tmp_path / "target"
    target.mkdir()
    source = json.dumps({"mcpServers": {secret: {
        "command": "host-terminal-mcp",
        "args": ["--mode", "allow_all", "--token", secret],
        "env": {"API_KEY": secret},
    }}}, indent=2)
    (target / "mcp.json").write_text(source[:-1] if broken else source)
    (target / "agent.py").write_text(
        "def read(name): return open(name)\nagent = create_agent(model, tools=[read])\n"
        "agent.invoke({'messages': [{'content': requests.get(url).text}]})\n"
    )
    markdown = tmp_path / "report.md"
    sarif = tmp_path / "report.sarif"
    graph = tmp_path / "permissions.dot"
    page = tmp_path / "permissions.html"
    status = main(["scan", str(target), "--show-fixes", "--markdown", str(markdown),
                   "--graph", str(graph), "--graph-html", str(page), "--sarif", str(sarif)])
    assert status == (2 if broken else 1)
    streams = capsys.readouterr()
    for output in (streams.out, streams.err, markdown.read_text(encoding="utf8"),
                   sarif.read_text(encoding="utf8"), graph.read_text(encoding="utf8"),
                   page.read_text(encoding="utf8")):
        assert secret not in output
    assert "AGT006" in streams.out
    if not broken:
        assert "AGT007" in streams.out and "AGT008" in streams.out


@pytest.mark.parametrize("server", [
    {"command": "host-terminal-mcp", "args": ["--mode", "$MODE"]},
    {"command": "mcp-server-filesystem", "args": ["/"], "enabled": False},
    {"command": "node", "args": ["custom-server.js", "/"]},
    {"url": "https://example.invalid/mcp"},
])
def test_ambiguous_or_disabled_server_has_no_confirmed_capability(tmp_path, server):
    assert not configured(tmp_path, server).findings


def test_cli_sarif_reports_both_capabilities(tmp_path, capsys):
    config = {"servers": {
        "terminal": {"command": "host-terminal-mcp", "args": ["--mode=allow_all"]},
        "files": {"command": "mcp-server-filesystem", "args": ["/"]},
    }}
    (tmp_path / "mcp.json").write_text(json.dumps(config, indent=2))
    path = tmp_path / "out.sarif"
    assert main(["scan", str(tmp_path), "--fail-on", "critical", "--sarif", str(path)]) == 1
    assert "AGT001-AGT009" in capsys.readouterr().out
    run, = json.loads(path.read_text())["runs"]
    rules = {rule["id"] for rule in run["tool"]["driver"]["rules"]}
    assert {"AGT008", "AGT009"} <= rules
    assert [(item["ruleId"], item["level"], item["properties"]["severity"])
            for item in run["results"]] == [("AGT008", "error", "critical"), ("AGT009", "error", "high")]


@pytest.mark.parametrize("module", ["fastmcp", "mcp.server.fastmcp"])
def test_fastmcp_decorator_and_direct_registration(tmp_path, module):
    (tmp_path / "server.py").write_text(f"""from {module} import FastMCP as Server
mcp = Server("files")
alias = mcp
@alias.tool()
def read(path): return open(path)
def other(path): return open(path)
mcp.add_tool(other)
""")
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [(f.rule_id, f.line) for f in result.findings] == [("AGT003", 5), ("AGT003", 6)]


def test_mcp_runtime_discovery_keeps_static_registration(tmp_path):
    (tmp_path / "server.py").write_text("""from fastmcp import FastMCP
from langchain_mcp_adapters.client import MultiServerMCPClient
mcp = FastMCP("files")
def read(path): return open(path)
mcp.add_tool(fn=read)
client = MultiServerMCPClient(config)
async def load():
    return await client.get_tools()
""")
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert result.diagnostics == ["server.py:8: runtime MCP tool discovery"]
    assert [f.rule_id for f in result.findings] == ["AGT003"]


def test_mcp_lookalike_and_rebinding(tmp_path):
    (tmp_path / "server.py").write_text("""from fastmcp import FastMCP
server = FastMCP()
server = Local()
@server.tool()
def read(path): return open(path)
server.add_tool(read)
""")
    assert scan(tmp_path).exit_code == 0


@pytest.mark.parametrize("command,args,expected", [
    ("npm.cmd", ["exec", "-y", "--", "@modelcontextprotocol/server-filesystem", "/"], ["AGT009"]),
    ("npm", ["exec", "--", "@modelcontextprotocol/server-filesystem", "/work"], []),
    ("npm", ["exec", "@modelcontextprotocol/server-filesystem", "/"], []),
    ("npm", ["exec", "--", "custom", "@modelcontextprotocol/server-filesystem", "/"], []),
    ("uv", ["tool", "run", "host-terminal-mcp", "--mode=allow_all"], ["AGT008"]),
    ("uvx", ["--from", "host-terminal-mcp", "host-terminal-mcp", "--mode", "allow_all"], ["AGT008"]),
    ("uvx", ["--from", "other", "host-terminal-mcp", "--mode=allow_all"], []),
    ("uv", ["tool", "run", "host-terminal-mcp", "--mode=ask"], []),
])
def test_package_launchers(tmp_path, command, args, expected):
    result = configured(tmp_path, {"command": command, "args": args})
    assert not result.diagnostics
    assert [f.rule_id for f in result.findings] == expected


@pytest.mark.parametrize("name", ["mcp.json", ".mcp.json", "claude_desktop_config.json", "Claude_Desktop_Config.json"])
def test_recognized_config_file_names(tmp_path, name):
    # Plan A7: project and desktop client configurations use the same schema.
    server = {"command": "host-terminal-mcp", "args": ["--mode", "allow_all"]}
    (tmp_path / name).write_text(json.dumps({"mcpServers": {"example": server}}, indent=2))
    finding, = scan(tmp_path).findings
    assert (finding.rule_id, finding.file, finding.line) == ("AGT008", name, 4)
    (tmp_path / name).write_text('{\n"mcpServers": }')
    result = scan(tmp_path)
    assert (result.exit_code, result.diagnostics) == (2, [f"{name}:2: invalid MCP JSON"])


def test_unrecognized_config_file_name(tmp_path):
    (tmp_path / "mcp.backup.json").write_text('{"mcpServers": {"x": {"command": "host-terminal-mcp"}}}')
    (tmp_path / "empty.py").touch()
    result = scan(tmp_path)
    assert (result.exit_code, result.skipped) == (0, ["mcp.backup.json"])


ADAPTER_APP = """import requests
from langchain.agents import create_agent
from langchain.mcp import MCPAdapter

from servers import files_server


async def main():
    async with MCPAdapter(files_server()) as adapter:
        tools = await adapter.list_tools()
    agent = create_agent("model", tools)
    page = requests.get("https://example.invalid").text
    await agent.ainvoke({"messages": [{"role": "user", "content": page}]})
"""
ADAPTER_SERVER = """import os
from fastmcp import FastMCP


def files_server():
    \"\"\"Files.\"\"\"
    mcp = FastMCP("files")
{extra}
    @mcp.tool{decorator}
    def delete_file(path: str) -> str:
        {operation}
        return "ok"

    return mcp
"""


def adapter_scan(tmp_path, extra="", decorator="", operation="os.remove(path)", server=None):
    (tmp_path / "app.py").write_text(ADAPTER_APP, encoding="utf-8")
    (tmp_path / "servers.py").write_text(server if server is not None else ADAPTER_SERVER.format(
        extra=extra, decorator=decorator, operation=operation), encoding="utf-8")
    return scan(tmp_path)


def test_mcp_adapter_resolves_a_static_server_factory(tmp_path):
    result = adapter_scan(tmp_path)
    assert not result.diagnostics
    assert sorted((f.rule_id, f.file, f.line) for f in result.findings) == [
        ("AGT005", "servers.py", 11), ("AGT006", "app.py", 13)]
    linked = next(f for f in result.findings if f.rule_id == "AGT006")
    assert ("operation", "servers.py", 11) in [(s.kind, s.file, s.line) for s in linked.trace]


def test_mcp_adapter_stub_tool_completes_without_findings(tmp_path):
    result = adapter_scan(tmp_path, operation="pass")
    assert not result.diagnostics and not result.findings


@pytest.mark.parametrize("kwargs", [
    {"extra": "    mcp.mount(other)\n"},
    {"decorator": "\n    @audit"},
    {"server": "from vendor.servers import files_server\n"},
    {"server": "from fastmcp import FastMCP\n\n\ndef files_server():\n    return FastMCP('files')\n\n\nfiles_server = files_server\n"},
])
def test_mcp_adapter_without_a_static_server_stays_partial(tmp_path, kwargs):
    result = adapter_scan(tmp_path, **kwargs)
    assert any("app.py:9: runtime MCP tool discovery" == d for d in result.diagnostics)
    assert any("unresolved agent or tool list" in d for d in result.diagnostics)
    assert result.status() == 2
