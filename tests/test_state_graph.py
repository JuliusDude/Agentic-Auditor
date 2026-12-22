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
