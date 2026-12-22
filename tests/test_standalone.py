import ast
import json

import pytest

from auditor.analysis import Scope
from auditor.cli import main
from auditor.project import Module
from auditor.scanner import scan


@pytest.mark.parametrize("binding, base, expected", [
    ("from langchain_core.tools import BaseTool as Tool", "Tool", True),
    ("import langchain.tools as lc", "lc.BaseTool", True),
    ("from crewai.tools import BaseTool", "BaseTool", True),
    ("from ..base_tool import BaseTool", "BaseTool", True),
    ("from another.tools import BaseTool", "BaseTool", False),
    ("import something", "BaseTool", False),
])
def test_class_binding(binding, base, expected):
    tree = ast.parse(f"{binding}\nclass Fetch({base}): pass\nclass Child(Fetch): pass")
    module = Module("crewai_tools/tools/fetch/tool.py", tree, None)
    scope = Scope(imports=dict(module.imports(tree.body[0])))
    assert scope.bind_class(tree.body[1]) is expected
    assert scope.bind_class(tree.body[2]) is expected
    scope.forget("Fetch")
    assert not scope.bind_class(tree.body[2])


def scan_tool(root, source):
    (root / "tool.py").write_text("from langchain_core.tools import BaseTool\n" + source)
    return scan(root)


@pytest.mark.parametrize("signature, operation, rule", [
    ("def _run", "open(value)", "AGT003"),
    ("async def _arun", "await client.execute(value)", "AGT002"),
    ("def _run", "requests.get(value)", "AGT004"),
    ("def _run", "os.system(value)", "AGT001"),
])
def test_standalone_evidence(tmp_path, signature, operation, rule):
    result = scan_tool(tmp_path, f"class Lookup(BaseTool):\n    {signature}(self, value):\n        return {operation}")
    assert not result.diagnostics
    item, = result.findings
    assert (item.rule_id, item.line, item.suggested_fix) == (rule, 4, None)
    assert "Standalone tool Lookup." in item.evidence
    assert "unconfirmed" in item.explanation
    assert [(s.kind, s.line) for s in item.trace] == [
        ("tool_definition", 3), ("parameter", 3), ("operation", 4),
    ]


@pytest.mark.parametrize("source", [
    "class Lookup(BaseTool):\n    def _run(self, value): return open(self.path)",
    "class Lookup(BaseTool):\n    def debug(self, value): return open(value)",
    "class BaseTool: pass\nclass Lookup(BaseTool):\n    def _run(self, value): return open(value)",
    "class Lookup(BaseTool):\n    def _run(self, value): return db.execute('SELECT ?', (value,))",
])
def test_unrelated_or_fixed_operands(tmp_path, source):
    assert scan_tool(tmp_path, source).exit_code == 0


@pytest.mark.parametrize("operation, rule", [
    ("self.process.run(commands=item)", "AGT001"),
    ("self.db.run_no_throw(item)", "AGT002"),
    ("self.requests_wrapper.aget(url=item)", "AGT004"),
])
def test_bound_instance_helper(tmp_path, operation, rule):
    result = scan_tool(tmp_path, f"""class Lookup(BaseTool):
    def _run(self, value):
        return self.lookup(item=value)
    def lookup(self, item):
        return {operation}
""")
    item, = result.findings
    assert item.rule_id == rule
    assert [(s.kind, s.line) for s in item.trace] == [
        ("tool_definition", 3), ("parameter", 3), ("helper", 4), ("operation", 6),
    ]


def test_wrapper_controls(tmp_path):
    result = scan_tool(tmp_path, """class Lookup(BaseTool):
    def _run(self, value, run_manager=None):
        self.db.run_no_throw('SELECT 1', parameters=value)
        self.requests_wrapper.post('https://example.invalid', value)
        self.process.run(run_manager)
        other.process.run(value)
        self.lookup('constant')
    def lookup(self, name):
        return self.process.run(name)
""")
    assert result.exit_code == 0


def test_recursive_method_is_bounded(tmp_path):
    result = scan_tool(tmp_path, """class Lookup(BaseTool):
    def _run(self, value):
        return self.helper(value)
    def helper(self, value):
        return self.helper(value)
""")
    assert result.exit_code == 2
    assert "helper analysis limit" in result.diagnostics[0]


def test_cli_standalone_is_not_a_permission(tmp_path, capsys):
    root = tmp_path / "source"
    root.mkdir()
    (root / "tool.py").write_text("""from crewai.tools import BaseTool
class Fetch(BaseTool):
    def _run(self, **kwargs):
        return requests.get(kwargs.get('url', self.default))
bot = create_agent(model, tools=[])
bot.invoke(requests.get(url).text)
""")

    def reports(prefix):
        md, sarif, dot = [tmp_path / (prefix + suffix) for suffix in (".md", ".sarif", ".dot")]
        assert main(["scan", str(root), "--show-fixes", "--markdown", str(md),
                     "--sarif", str(sarif), "--graph", str(dot)]) == 1
        return (capsys.readouterr().out, md.read_bytes(), sarif.read_bytes(), dot.read_bytes())

    first = reports("first")
    assert first == reports("second")
    terminal, markdown, sarif, graph = first
    for report in (terminal, markdown.decode()):
        assert "Standalone tool Fetch._run" in report
        assert "Preview only" not in report
    item, = json.loads(sarif)["runs"][0]["results"]
    assert item["ruleId"] == "AGT004"
    assert "unconfirmed" in item["message"]["text"]
    steps = item["codeFlows"][0]["threadFlows"][0]["locations"]
    assert steps[0]["kinds"] == ["tool_definition"]
    assert b"Fetch" not in graph and b" -> " not in graph


def test_local_module_lookalike(tmp_path):
    (tmp_path / "langchain_core").mkdir()
    (tmp_path / "langchain_core/tools.py").write_text("class BaseTool: pass")
    result = scan_tool(tmp_path, "class Read(BaseTool):\n    def _run(self, name): return open(name)")
    assert result.exit_code == 0
