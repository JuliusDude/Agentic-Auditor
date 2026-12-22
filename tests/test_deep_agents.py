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
