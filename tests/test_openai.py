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
def test_unregistered_tools_are_inspected_without_ownership(tmp_path, binding):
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
    assert [(f.rule_id, f.line) for f in result.findings] == [("AGT005", 6), ("AGT003", 4)]
    unused, read = result.findings
    assert unused.evidence.startswith("Unregistered tool unused:")
    assert read.evidence.startswith("Registered tool:")
    assert not any(f.rule_id == "AGT006" for f in result.findings)


def test_unknown_decorator_is_partial(tmp_path):
    (tmp_path / "bot.py").write_text("""import agents
@custom
def read(path): return open(path)
bot = agents.Agent(name='bot', tools=[read])
""")
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert result.diagnostics == ["bot.py:4: unsupported OpenAI tool decorator"]


def test_openai_cross_file_evidence_matches_local_helpers(tmp_path):
    operation = "def load(name):\n    return open(name).read()\n"
    source = "def page():\n    return requests.get(url).text\n"
    tool = "import agents as sdk\n@sdk.function_tool\ndef read(name):\n    return load(name)\n"
    runner = ("from agents import Agent, Runner\nbot = Agent(name='A', tools=[read])\n"
              "Runner.run_sync(bot, input=page())\n")
    single = tmp_path / "single"
    single.mkdir()
    (single / "bot.py").write_text(operation + source + tool + runner)
    multiple = tmp_path / "multi"
    multiple.mkdir()
    (multiple / "storage.py").write_text(operation)
    (multiple / "source.py").write_text(source)
    (multiple / "tools.py").write_text("from storage import load\n" + tool)
    (multiple / "bot.py").write_text("from tools import read\nfrom source import page\n" + runner)

    def evidence(root):
        result = scan(root)
        assert not result.diagnostics
        return {f.rule_id: (f.severity, [step.kind for step in f.trace]) for f in result.findings}

    assert evidence(single) == evidence(multiple)
    result = scan(multiple)
    findings = {f.rule_id: f for f in result.findings}
    assert set(findings) == {"AGT003", "AGT006"}
    assert [(s.kind, s.file, s.line) for s in findings["AGT006"].trace] == [
        ("source", "source.py", 2), ("helper", "bot.py", 5),
        ("message", "bot.py", 5), ("invoke", "bot.py", 5),
        ("registration", "bot.py", 4), ("helper", "tools.py", 5),
        ("operation", "storage.py", 2),
    ]


@pytest.mark.parametrize("extra, reason", [
    ("other = Agent(name='b', handoffs=[bot])", "unsupported OpenAI handoffs"),
    ("Runner.run_streamed(bot, 'hello')", "agents.Runner.run_streamed"),
    ("other = Agent(name='b', tools=fetch())", "unresolved agent or tool list"),
    ("items = []\nitems.extend(dynamic)\nother = Agent(name='b', tools=items)",
     "unresolved agent or tool list"),
    ("other = Agent(name='b', tools=[*dynamic])", "unresolved registered tool"),
])
def test_partial_retains_known_capabilities(tmp_path, extra, reason):
    (tmp_path / "bot.py").write_text("""from agents import Agent, Runner, function_tool
@function_tool
def read(path): return open(path)
bot = Agent(name='a', tools=[read])
""" + extra)
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert any(reason in diagnostic for diagnostic in result.diagnostics)
    assert [f.rule_id for f in result.findings] == ["AGT003"]


def test_static_scan_never_imports_sdk_or_executes_target(tmp_path, monkeypatch):
    import sys

    class RejectSDK:
        def find_spec(self, fullname, path=None, target=None):
            if fullname.split(".")[0] == "agents":
                pytest.fail("Scanner tried to import the target SDK")

    monkeypatch.setattr(sys, "meta_path", [RejectSDK(), *sys.meta_path])
    (tmp_path / "agent.py").write_text("""from agents import Agent, Runner, function_tool
@function_tool
def read(path): return open(path)
bot = Agent(name='bot', tools=[read])
Runner.run_sync(bot, requests.get(url).text)
raise RuntimeError("target executed")
""")
    result = scan(tmp_path)
    assert not result.diagnostics
    assert {f.rule_id for f in result.findings} == {"AGT003", "AGT006"}
