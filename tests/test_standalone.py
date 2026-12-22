import ast

import pytest

from auditor.analysis import Scope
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
