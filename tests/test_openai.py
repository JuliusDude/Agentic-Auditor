import ast

import pytest

from auditor.frameworks import OPENAI
from auditor.scanner import scan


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


@pytest.mark.parametrize("binding", [
    "from agents import function_tool as expose",
    "from agents.decorators import tool as expose",
])
def test_only_explicit_tools_are_inspected(tmp_path, binding):
    source = f"""from agents import Agent as Bot
{binding}
@expose
def read(path): return open(path)
@expose
def unused(text): return outbox.send(text)
a = Bot(name='a', tools=[read])
b = Bot(name='b')
"""
    (tmp_path / "agent.py").write_text(source)
    result = scan(tmp_path)
    assert result.diagnostics == []
    assert [(f.rule_id, f.line) for f in result.findings] == [("AGT003", 4)]


def test_unknown_decorator_is_partial(tmp_path):
    (tmp_path / "bot.py").write_text("""import agents
@custom
def read(path): return open(path)
bot = agents.Agent(name='bot', tools=[read])
""")
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert result.diagnostics == ["bot.py:4: unsupported OpenAI tool decorator"]
