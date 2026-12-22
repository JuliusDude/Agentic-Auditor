from auditor.scanner import scan


def deep(root, body):
    (root / "deep.py").write_text("""from deepagents import create_deep_agent
import requests
def read(path): return open(path)
def fetch(): return requests.get(url).text
""" + body)
    return scan(root)


def test_child_tools_are_not_shared(tmp_path):
    result = deep(tmp_path, """search = {"name": "search", "tools": [fetch]}
tools = [read]
team = [search, {"name": "files", "tools": tools}]
agent = create_deep_agent(subagents=team)
""")
    assert not result.diagnostics
    assert [f.rule_id for f in result.findings] == ["AGT003"]


def test_local_result_and_dynamic_sibling(tmp_path):
    result = deep(tmp_path, """agent = create_deep_agent(tools=[], subagents=[
    {"name": "files", "tools": [fetch, read]}, dynamic])
""")
    assert result.exit_code == 2
    linked, = [f for f in result.findings if f.rule_id == "AGT006"]
    assert linked.trace[-2].label == "files has read"


def test_parent_can_delegate_but_unrelated_agent_cannot(tmp_path):
    result = deep(tmp_path, """child = {"name": "files", "tools": [read]}
agent = create_deep_agent(subagents=[child])
other = create_deep_agent(tools=[])
other.invoke({"messages": [fetch()]})
agent.invoke({"messages": [fetch()]})
""")
    assert not result.diagnostics
    linked, = [f for f in result.findings if f.rule_id == "AGT006"]
    assert [(s.kind, s.line) for s in linked.trace[-4:]] == [
        ("invoke", 9), ("delegation", 5), ("registration", 5), ("operation", 3)]


def test_child_return_to_parent_across_files(tmp_path):
    (tmp_path / "sources.py").write_text("import requests\ndef news():\n    return requests.get(url).text")
    result = deep(tmp_path, """from sources import news
agent = create_deep_agent(tools=[read], subagents=[
    {"name": "research", "tools": [news]}])
""")
    assert not result.diagnostics
    linked, = [f for f in result.findings if f.rule_id == "AGT006"]
    assert [(s.file, s.line) for s in linked.trace] == [
        ("sources.py", 3), ("sources.py", 3), ("deep.py", 7), ("deep.py", 6), ("deep.py", 3)]


def test_report_identifies_supported_frameworks(tmp_path):
    from auditor.report import render

    result = deep(tmp_path, "agent = create_deep_agent(tools=[])")
    for markdown in (False, True):
        report = render(result, markdown=markdown)
        for name in ("LangGraph", "Deep Agents", "FastMCP", "Pydantic AI"):
            assert name in report
