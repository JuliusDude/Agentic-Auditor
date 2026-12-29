"""Shared agent scenarios. Each renderer preserves the numbered source slots."""

from dataclasses import dataclass

import pytest


@dataclass(frozen=True)
class Expected:
    rule: str
    file: str
    line: int
    trace: tuple[str, ...]


@dataclass(frozen=True)
class Scenario:
    name: str
    actions: tuple[str, ...]
    findings: tuple[Expected, ...]
    status: int
    diagnostic: str = ""


READ = Expected("AGT003", "tools.py", 3, ("parameter", "operation"))
# Section 22.2: a decorated tool no recognized registration uses is inspected on its own.
UNREGISTERED = Expected("AGT003", "tools.py", 3, ("tool_definition", "parameter", "operation"))
FLOW = Expected("AGT006", "agent.py", 6, ("source", "message", "invoke", "registration", "operation"))
CASES = (
    Scenario("imported-alias", ("register", "other", "send"), (READ, FLOW), 1),
    Scenario("async", ("register", "other", "await"), (READ, FLOW), 1),
    Scenario("isolated", ("register", "other", "send-other"), (READ,), 1),
    Scenario("reassigned", ("register", "reset", "send"), (READ,), 1),
    Scenario("mutated", ("list", "append", "register-list"), (UNREGISTERED,), 2, "unresolved agent or tool list"),
    Scenario("no-tools", ("reset", "other", "send"), (UNREGISTERED,), 1),
)


def test_contract():
    assert len({case.name for case in CASES}) == len(CASES)
    for case in CASES:
        assert len(case.actions) == 3
        assert case.status == (2 if case.diagnostic else int(bool(case.findings)))
        for finding in case.findings:
            assert finding.rule and finding.file and finding.line > 0
            assert finding.trace[-1] == "operation"


def render_case(case, factory, actions, tools):
    lines = [factory, "from tools import read as lookup", "async def main():",
             *["    " + actions[action] for action in case.actions]]
    return {"agent.py": "\n".join(lines) + "\n", "tools.py": tools}


def langchain(case):
    actions = {
        "register": "bot = build(model, tools=[lookup])",
        "other": "other = build(model, tools=[])",
        "reset": "bot = build(model, tools=[])",
        "send": "bot.invoke({'messages': [{'content': requests.get(url).text}]})",
        "await": "await bot.ainvoke({'messages': [{'content': requests.get(url).text}]})",
        "send-other": "other.invoke({'messages': [{'content': requests.get(url).text}]})",
        "list": "choices = []",
        "append": "choices.append(lookup)",
        "register-list": "bot = build(model, tools=choices)",
    }
    return render_case(case, "from langchain.agents import create_agent as build", actions,
                       "@tool\ndef read(name):\n    return open(name).read()\n")


def openai(case):
    actions = {
        "register": "bot = Bot(name='a', tools=[lookup])",
        "other": "other = Bot(name='b')",
        "reset": "bot = Bot(name='c')",
        "send": "Run.run_sync(bot, requests.get(url).text)",
        "await": "await Run.run(starting_agent=bot, input=requests.get(url).text)",
        "send-other": "Run.run_sync(other, requests.get(url).text)",
        "list": "choices = []",
        "append": "choices.append(lookup)",
        "register-list": "bot = Bot(name='a', tools=choices)",
    }
    return render_case(case, "from agents import Agent as Bot, Runner as Run", actions,
                       "from agents import function_tool as expose\n@expose\ndef read(name): return open(name).read()\n")


def check_case(root, case, files):
    from auditor.scanner import scan

    for name, source in files.items():
        (root / name).write_text(source, encoding="utf8")
    result = scan(root)
    assert result.exit_code == case.status, result.diagnostics
    assert result.diagnostics == ([f"agent.py:6: {case.diagnostic}"] if case.diagnostic else [])
    actual = [Expected(f.rule_id, f.file, f.line, tuple(s.kind for s in f.trace))
              for f in result.findings]
    assert sorted(actual, key=lambda f: f.rule) == list(case.findings)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
@pytest.mark.parametrize("renderer", [langchain, openai])
def test_framework(tmp_path, case, renderer):
    check_case(tmp_path, case, renderer(case))


@pytest.mark.parametrize("entry", [
    "deepagents.create_deep_agent",
])
def test_partial_sdk_retains_independent_findings(tmp_path, entry):
    module, symbol = entry.rsplit(".", 1)
    case = Scenario(entry, ("register", "import", "unsupported"), (READ,), 2,
                    f"unsupported agent SDK entry point: {entry}")
    files = langchain(CASES[0])
    lines = files["agent.py"].splitlines()
    lines[4:] = [f"    from {module} import {symbol}", f"    other = {symbol}()"]
    files["agent.py"] = "\n".join(lines)
    check_case(tmp_path, case, files)


def test_silent_success_fails_partial_contract(tmp_path):
    case = Scenario("silent", (), (), 2, "unsupported registration")
    with pytest.raises(AssertionError):
        check_case(tmp_path, case, {"agent.py": "pass\n"})


@pytest.mark.parametrize("source, expected", [
    ("tool", True), ("alias('read')", True), ("other.tool", False),
])
def test_langchain_decorator(source, expected):
    import ast
    from auditor.frameworks import LANGCHAIN

    decorator = ast.parse(source, mode="eval").body
    assert LANGCHAIN.is_tool_decorator(decorator, {"alias": "langchain.tools.tool"}) is expected
