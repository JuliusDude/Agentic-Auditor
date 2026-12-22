import ast

import pytest

from auditor.analysis import Scope
from auditor.project import Module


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
