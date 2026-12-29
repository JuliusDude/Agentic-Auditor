"""Section 22.4: values carried from one loop iteration to the next."""

import pytest

from auditor.scanner import scan


HEAD = ("import os\nfrom langchain.agents import create_agent\nfrom langchain_core.tools import tool\n\n\n"
        "@tool\n{asyncdef}def t(arg: str):\n")
TAIL = "\n\nagent = create_agent('m', tools=[t])\n"


def findings(tmp_path, body, asyncdef=""):
    lines = "".join("    " + line + "\n" for line in body.splitlines())
    (tmp_path / "agent.py").write_text(HEAD.format(asyncdef=asyncdef) + lines + TAIL, encoding="utf-8")
    result = scan(tmp_path)
    return result, [(f.rule_id, f.line) for f in result.findings]


@pytest.mark.parametrize("body, line", [
    ("x = 'ls'\nfor _ in range(2):\n    os.system(x)\n    x = arg", 10),
    ("x = 'ls'\nwhile True:\n    os.system(x)\n    x = arg", 10),
    ("x = 'ls'\nwhile x:\n    os.system(x)\n    x = arg\n    break", 10),
    ("x = 'ls'\ny = 'pwd'\nfor _ in range(3):\n    os.system(y)\n    y = x\n    x = arg", 11),
    ("x = 'ls'\nfor a in range(2):\n    for b in range(2):\n        os.system(x)\n        x = arg", 11),
    ("x = ''\nfor _ in range(2):\n    os.system(x)\n    x += arg", 10),
])
def test_late_taint_reaches_earlier_operation(tmp_path, body, line):
    result, found = findings(tmp_path, body)
    assert not result.diagnostics
    assert found == [("AGT001", line)]


def test_async_for(tmp_path):
    result, found = findings(tmp_path, "x = 'ls'\nasync for _ in stream():\n    os.system(x)\n    x = arg", asyncdef="async ")
    assert found == [("AGT001", 10)]


@pytest.mark.parametrize("body", [
    "for _ in range(2):\n    x = 'ls'\n    os.system(x)\n    x = arg",
    "x = 'ls'\nwhile True:\n    os.system(x)",
    "for item in ['a', 'b']:\n    os.system(item)",
])
def test_fixed_values_stay_clean(tmp_path, body):
    result, found = findings(tmp_path, body)
    assert not result.diagnostics and found == []


def test_operation_reported_once_with_one_warning(tmp_path):
    body = "for _ in range(2):\n    os.system(arg)\n    match arg:\n        case [part]:\n            pass"
    result, found = findings(tmp_path, body)
    assert found == [("AGT001", 9)]
    assert sum("unsupported input pattern binding" in d for d in result.diagnostics) == 1


def test_nesting_limit_is_partial(tmp_path):
    body = "x = 'ls'\n" + "".join("    " * i + "for _ in range(2):\n" for i in range(5)) + "    " * 5 + "os.system(x)\n" + "    " * 5 + "x = arg"
    result, found = findings(tmp_path, body)
    assert any("loop nesting limit reached" in d for d in result.diagnostics)
    assert result.status() == 2
