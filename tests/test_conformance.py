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
FLOW = Expected("AGT006", "agent.py", 6, ("source", "message", "invoke", "registration", "operation"))
CASES = (
    Scenario("imported-alias", ("register", "other", "send"), (READ, FLOW), 1),
    Scenario("async", ("register", "other", "await"), (READ, FLOW), 1),
    Scenario("isolated", ("register", "other", "send-other"), (READ,), 1),
    Scenario("reassigned", ("register", "reset", "send"), (READ,), 1),
    Scenario("mutated", ("list", "append", "register-list"), (), 2, "unresolved agent or tool list"),
    Scenario("no-tools", ("reset", "other", "send"), (), 0),
)


def test_contract():
    assert len({case.name for case in CASES}) == len(CASES)
    for case in CASES:
        assert len(case.actions) == 3
        assert case.status == (2 if case.diagnostic else int(bool(case.findings)))
        for finding in case.findings:
            assert finding.rule and finding.file and finding.line > 0
            assert finding.trace[-1] == "operation"


def langchain(case):
    actions = {
        "register": "bot = build(model, tools=[lookup])",
        "other": "other = build(model, tools=[])",
        "reset": "bot = build(model, tools=[])",
        "send": "bot.invoke(message)",
        "await": "await bot.ainvoke(message)",
        "send-other": "other.invoke(message)",
        "list": "choices = []",
        "append": "choices.append(lookup)",
        "register-list": "bot = build(model, tools=choices)",
    }
    lines = [
        "from langchain.agents import create_agent as build",
        "from tools import read as lookup",
        "async def main():",
        *["    " + actions[action] for action in case.actions],
    ]
    for index, line in enumerate(lines):
        if "(message)" in line:
            lines[index] = line.replace("message", "{'messages': [{'content': requests.get(url).text}]}")
    return {
        "agent.py": "\n".join(lines) + "\n",
        "tools.py": "@tool\ndef read(name):\n    return open(name).read()\n",
    }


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
def test_langchain(tmp_path, case):
    check_case(tmp_path, case, langchain(case))


@pytest.mark.parametrize("entry", [
    "agents.Agent", "pydantic_ai.Agent", "langgraph.graph.StateGraph",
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
