import pytest

from auditor.scanner import scan


def graph(root, code):
    (root / "flow.py").write_text(
        "from langgraph.graph import StateGraph as Builder, START, END\n"
        "from langgraph.prebuilt import ToolNode\n" + code
    )
    return scan(root)


def test_constructor_alias_and_unhandled_context(tmp_path):
    assert graph(tmp_path, "flow = Builder(State)\nalias = flow").exit_code == 0
    assert graph(tmp_path, "consume(Builder(State))").exit_code == 2


def test_local_constructor_lookalike(tmp_path):
    assert graph(tmp_path, "class Builder: pass\nconsume(Builder(State))").exit_code == 0


def test_nodes_are_owned_by_individual_graphs(tmp_path):
    result = graph(tmp_path, """def read(path): return open(path)
def safe(text): return text
first = Builder(State)
alias = first
second = Builder(State)
tools = ToolNode([read])
alias.add_node("tools", tools)
second.add_node("tools", ToolNode(tools=[safe]))
first.add_node(safe)
""")
    assert not result.diagnostics
    assert [f.rule_id for f in result.findings] == ["AGT003"]


def test_unregistered_tool_node_is_quiet(tmp_path):
    result = graph(tmp_path, """def read(path): return open(path)
tools = ToolNode([read])
""")
    assert result.exit_code == 0


def test_state_transfer_reaches_fixed_point():
    import ast
    from auditor.analysis import Scope
    from auditor.project import Module
    from auditor.state_graph import Builder, Node

    tree = ast.parse("def copy(state): return {'messages': [state['text']]}")
    fn = tree.body[0]
    scope = Scope(module=Module("flow.py", tree, None), functions={"copy": (fn, False)})
    builder = Builder(1)
    action = ast.Name(id="copy")
    builder.nodes["copy"] = Node("copy", 2, action)
    builder.nodes["tools"] = Node("tools", 3, action, tools=ast.List(elts=[]))
    builder.edges = {"__start__": ["copy"], "copy": ["tools"], "tools": ["copy"]}
    paths = list(builder.paths({"text": {"external"}}, scope, pytest.fail))
    assert len(paths) == 1
    assert paths[0][1] == {"external"}


FLOW = """import requests
def read(path): return open(path)
def copy(state):
    text = state["text"]
    return {"messages": [text]}
g = Builder(State)
g.add_node(copy)
g.add_node("tools", ToolNode([read]))
g.add_edge(START, "copy")
g.add_edge("copy", "tools")
app = g.compile()
"""


@pytest.mark.parametrize("key, expected", [("text", 1), ("other", 0)])
def test_compiled_graph_ingress(tmp_path, key, expected):
    result = graph(tmp_path, FLOW + f"""async def run():
    payload = {{"{key}": requests.get(url).text}}
    return await app.ainvoke(input=payload)
""")
    assert not result.diagnostics
    assert sum(f.rule_id == "AGT006" for f in result.findings) == expected


def test_compile_freezes_edges(tmp_path):
    code = FLOW.replace('g.add_edge("copy", "tools")', '')
    result = graph(tmp_path, code + """g.add_edge("copy", "tools")
app.invoke({"text": requests.get(url).text})
""")
    assert [f.rule_id for f in result.findings] == ["AGT003"]


def test_node_source_exports_stable_registration_locations(tmp_path):
    from auditor.graph import render_graph
    from auditor.sarif import render_sarif

    result = graph(tmp_path, FLOW.replace('state["text"]', 'requests.get(url).text')
                   + 'app.invoke({})')
    linked, = [f for f in result.findings if f.rule_id == "AGT006"]
    assert [(s.label, s.line) for s in linked.trace if s.kind == "graph_node"] == [
        ("app node copy", 9), ("app node tools", 10)]
    again = scan(tmp_path)
    assert render_graph(result) == render_graph(again)
    assert 'shape=hexagon, label="app node tools (flow.py:10)"' in render_graph(result)
    assert render_sarif(result) == render_sarif(again)
    assert "app node copy" in render_sarif(result)


@pytest.mark.parametrize("extra", [
    'g.add_node(dynamic, fn)', 'g.add_edge("copy", target)',
    'g.add_conditional_edges("copy", decide)', 'g.add_edge("copy", "missing")',
    'g.add_node("more", ToolNode(load()))', 'g.add_sequence(nodes)',
    'if enabled: g.add_edge("copy", "tools")',
])
def test_partial_graph_keeps_known_path(tmp_path, extra):
    result = graph(tmp_path, FLOW.replace("app =", extra + "\napp =")
                   + 'app.invoke({"text": requests.get(url).text})')
    assert result.exit_code == 2
    assert result.diagnostics
    assert {f.rule_id for f in result.findings} == {"AGT003", "AGT006"}


def test_static_conditional_paths(tmp_path):
    result = graph(tmp_path, FLOW.replace('g.add_edge("copy", "tools")', """def choose(state):
    if state["done"]: return END
    return "tools"
g.add_conditional_edges("copy", choose)""") + 'app.invoke({"text": requests.get(url).text})')
    assert not result.diagnostics
    assert any(f.rule_id == "AGT006" for f in result.findings)
