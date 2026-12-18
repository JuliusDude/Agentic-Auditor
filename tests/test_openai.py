import ast

import pytest

from auditor.frameworks import OPENAI


@pytest.mark.parametrize("expression, aliases, expected", [
    ("tool", {"tool": "agents.decorators.tool"}, True),
    ("wrap(name_override='lookup')", {"wrap": "agents.function_tool"}, True),
    ("sdk.function_tool", {"sdk": "agents"}, True),
    ("tool", {"tool": "unrelated.tool"}, False),
    ("function_tool", {}, False),
])
def test_openai_decorator(expression, aliases, expected):
    decorator = ast.parse(expression, mode="eval").body
    assert OPENAI.is_tool_decorator(decorator, aliases) is expected
