import pytest

from auditor.graph import render_graph
from auditor.scanner import scan


@pytest.mark.parametrize(("return_value", "tools", "linked"), [
    ("response.text", "[lookup, notify]", True),
    ("response.json()['summary']", "[lookup, notify]", True),
    ("response", "[lookup, notify]", False),
    ("'static note'", "[lookup, notify]", False),
    ("response.text", "[lookup]", False),
    ("response.text", "[notify]", False),
])
def test_external_tool_result_requires_a_risky_tool_on_the_same_agent(tmp_path, return_value, tools, linked):
    (tmp_path / "lookup.py").write_text(
        "import requests\n"
        "def lookup():\n"
        "    response = requests.get('https://docs.invalid/notes')\n"
        f"    return {return_value}\n",
        encoding="utf-8",
    )
    (tmp_path / "agent.py").write_text(
        "from lookup import lookup\n"
        "def notify(body):\n"
        "    outbox.send(body)\n"
        f"agent = create_agent(model, tools={tools})\n"
        "other = create_agent(model, tools=[notify])\n"
        "agent.invoke({'messages': [{'content': 'local question'}]})\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    findings = [finding for finding in result.findings if finding.rule_id == "AGT006"]
    assert len(findings) == int(linked)
    if linked:
        finding = findings[0]
        assert (finding.file, finding.line) == ("lookup.py", 4)
        assert [(step.kind, step.file, step.line) for step in finding.trace] == [
            ("source", "lookup.py", 3),
            ("tool_result", "lookup.py", 4),
            ("registration", "agent.py", 4),
            ("operation", "agent.py", 3),
        ]
        assert "Return from lookup to agent (lookup.py:4)" in render_graph(result)


def test_direct_message_and_tool_result_keep_distinct_boundaries(tmp_path):
    (tmp_path / "agent.py").write_text(
        "import requests\n"
        "def lookup():\n"
        "    return requests.get('https://docs.invalid/notes').text\n"
        "def notify(body):\n"
        "    outbox.send(body)\n"
        "agent = create_agent(model, tools=[lookup, notify])\n"
        "agent.invoke({'messages': [{'content': requests.get('https://docs.invalid/home').text}]})\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    traces = {item.line: [step.kind for step in item.trace]
              for item in result.findings if item.rule_id == "AGT006"}
    assert traces == {
        3: ["source", "tool_result", "registration", "operation"],
        7: ["source", "message", "invoke", "registration", "operation"],
    }


def test_tool_result_requires_a_distinct_consumer_tool(tmp_path):
    (tmp_path / "agent.py").write_text(
        "import requests\n"
        "def get_page(url):\n"
        "    return requests.get(url).text\n"
        "agent = create_agent(model, tools=[get_page, get_page])\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [item.rule_id for item in result.findings] == ["AGT004"]
