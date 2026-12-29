"""Section 22.1: recognized but unsupported tool registration must not pass silently."""

import pytest

from auditor.scanner import scan


BODY = "def run(arg: str):\n    os.system(arg)\n"


@pytest.mark.parametrize("source, symbol", [
    ("from langgraph.prebuilt import create_react_agent\nfrom langchain_core.tools import tool\n@tool\n" + BODY
     + "agent = create_react_agent('m', [run])\n", "langgraph.prebuilt.create_react_agent"),
    ("from langchain_core.tools import tool\n@tool\n" + BODY + "llm = llm.bind_tools([run])\n", "bind_tools"),
    ("from langchain_core.tools import StructuredTool\n" + BODY + "t = StructuredTool.from_function(run)\n",
     "langchain_core.tools.StructuredTool.from_function"),
    ("import langchain_core.tools as lct\n" + BODY + "t = lct.Tool.from_function(run)\n",
     "langchain_core.tools.Tool.from_function"),
    ("from crewai.tools import tool\n@tool('x')\n" + BODY, "crewai.tools.tool"),
    ("from smolagents import tool as smol_tool\n@smol_tool\n" + BODY, "smolagents.tool"),
    ("from smolagents import CodeAgent\n" + BODY + "agent = CodeAgent(tools=[run], model=m)\n", "smolagents.CodeAgent"),
    ("from llama_index.core.tools import FunctionTool\n" + BODY + "t = FunctionTool.from_defaults(fn=run)\n",
     "llama_index.core.tools.FunctionTool.from_defaults"),
    ("from autogen import register_function\n" + BODY + "register_function(run, caller=a, executor=b)\n",
     "autogen.register_function"),
])
def test_unsupported_registration_is_partial(tmp_path, source, symbol):
    (tmp_path / "agent.py").write_text("import os\n" + source, encoding="utf-8")
    result = scan(tmp_path)
    assert f"unsupported tool registration: {symbol}" in " ".join(result.diagnostics)
    assert result.status() == 2


def test_inside_a_function_body(tmp_path):
    (tmp_path / "agent.py").write_text(
        "import os\nfrom langgraph.prebuilt import create_react_agent\n" + BODY
        + "def build():\n    return create_react_agent('m', [run])\n", encoding="utf-8")
    assert scan(tmp_path).status() == 2


@pytest.mark.parametrize("files", [
    # Supported LangChain registration stays complete and reports the operation.
    {"agent.py": "import os\nfrom langchain.agents import create_agent\nfrom langchain_core.tools import tool\n@tool\n"
                 + BODY + "agent = create_agent('m', tools=[run])\n"},
    # Local packages that shadow a framework name are not the framework.
    {"smolagents.py": "def tool(fn):\n    return fn\n",
     "agent.py": "import os\nfrom smolagents import tool\n@tool\n" + BODY},
    {"crewai/__init__.py": "", "crewai/tools.py": "def tool(name):\n    return lambda fn: fn\n",
     "agent.py": "import os\nfrom crewai.tools import tool\n@tool('x')\n" + BODY},
    # Unrelated names and attributes.
    {"agent.py": "import os\nfrom mylib import register_function\n" + BODY + "register_function(run)\n"},
    {"agent.py": "import os\n" + BODY + "binder.bind(run)\n"},
])
def test_controls_stay_complete(tmp_path, files):
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    result = scan(tmp_path)
    assert not any("unsupported tool registration" in d for d in result.diagnostics)
    assert result.status() in (0, 1)


# Section 22.2: decorated tools that no recognized registration uses.
TOOL = "import os\nfrom langchain_core.tools import tool\n\n\n@tool\ndef t(arg: str):\n    {body}\n"


def write(tmp_path, files):
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return scan(tmp_path)


def test_unregistered_tool_is_inspected(tmp_path):
    result = write(tmp_path, {"tools.py": TOOL.format(body="os.system(arg)")})
    finding, = result.findings
    assert (finding.rule_id, finding.file, finding.line, result.status()) == ("AGT001", "tools.py", 7, 1)
    assert finding.evidence == "Unregistered tool t: Command or code execution"
    assert "Agent registration is unconfirmed." in finding.explanation
    assert [step.kind for step in finding.trace] == ["tool_definition", "parameter", "operation"]
    assert finding.suggested_fix is None


def test_harmless_unregistered_tool_stays_clean(tmp_path):
    result = write(tmp_path, {"tools.py": TOOL.format(body="return arg.upper()")})
    assert result.status() == 0 and not result.findings


def test_registration_in_another_file_is_not_reported_twice(tmp_path):
    result = write(tmp_path, {
        "tools.py": TOOL.format(body="os.system(arg)"),
        "agent.py": "from langchain.agents import create_agent\nfrom tools import t\n\nagent = create_agent('m', tools=[t])\n",
    })
    finding, = result.findings
    assert finding.evidence.startswith("Registered tool:")


def test_unregistered_openai_tool(tmp_path):
    result = write(tmp_path, {"tools.py": "import os\nfrom agents import function_tool\n\n\n@function_tool\ndef t(arg: str):\n    os.system(arg)\n"})
    assert [f.evidence for f in result.findings] == ["Unregistered tool t: Command or code execution"]


def test_undecorated_function_is_not_a_tool(tmp_path):
    result = write(tmp_path, {"helpers.py": "import os\n\n\ndef t(arg: str):\n    os.system(arg)\n"})
    assert not result.findings
