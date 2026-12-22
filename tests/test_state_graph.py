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
