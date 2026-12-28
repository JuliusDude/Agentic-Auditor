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


LOOP_TOOL = """import httpx
from markdownify import markdownify


def fetch(url):
    try:
        response = httpx.get(url)
        return markdownify(response.text)
    except Exception as error:
        return f"Error: {{error}}"


def lookup(query):
    texts = []
    for result in search(query):
{body}
    return {returned}
"""


@pytest.mark.parametrize(("body", "returned", "linked"), [
    # The pinned Deep Agents shape: appended f-strings joined with chr(10).
    ("        content = fetch(result['url'])\n        texts.append(f'## {content}')", "f'Found: {chr(10).join(texts)}'", True),
    ("        texts.append(fetch(result['url']))", "' | '.join(texts)", True),
    ("        texts += [fetch(result['url'])]", "texts", True),
    ("        texts.extend([fetch(result['url'])])", "texts", True),
    ("        note = fetch(result['url'])\n        texts.append(result['title'])", "texts", False),
    ("        texts.append(result['title'])", "texts", False),
    ("        texts.append(fetch(result['url']))", "len(texts)", False),
])
def test_loop_built_tool_results(tmp_path, body, returned, linked):
    (tmp_path / "lookup.py").write_text(LOOP_TOOL.format(body=body, returned=returned), encoding="utf-8")
    (tmp_path / "agent.py").write_text(
        "from lookup import lookup\n"
        "def notify(body):\n"
        "    outbox.send(body)\n"
        "agent = create_agent(model, tools=[lookup, notify])\n"
        "agent.invoke({'messages': [{'content': 'local question'}]})\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    findings = [finding for finding in result.findings if finding.rule_id == "AGT006"]
    assert len(findings) == int(linked)
    if linked:
        source, *rest = findings[0].trace
        assert (source.kind, source.file, source.line) == ("source", "lookup.py", 7)
        assert ("helper", "lookup.py") == (rest[0].kind, rest[0].file)
        assert rest[1].kind == "tool_result"


DEEP = """from deepagents import create_deep_agent
import httpx


def search(query):
{body}
    return text


def notify(body):
    outbox.send(body)


agent = create_deep_agent(tools=[search, notify])
"""


@pytest.mark.parametrize(("body", "partial"), [
    ("    text = ''\n    for page in pages:\n        text += httpx.get(page).text", False),
    ("    text = ''\n    for page in pages:\n        if page:\n            text += httpx.get(page).text", True),
    ("    text = ''\n    for page in pages:\n        text += httpx.get(page).text\n        break", True),
    ("    text = ''\n    while pages:\n        text += httpx.get(pages.pop()).text", True),
])
def test_unmodelled_deep_agents_loops_stay_partial(tmp_path, body, partial):
    (tmp_path / "agent.py").write_text(DEEP.format(body=body), encoding="utf-8")
    result = scan(tmp_path)
    loops = [d for d in result.diagnostics if "unsupported loop in Deep Agents tool result" in d]
    assert bool(loops) is partial
    assert any(f.rule_id == "AGT006" for f in result.findings) is not partial


def test_try_requires_every_branch_to_return(tmp_path):
    source = LOOP_TOOL.replace("        return f\"Error: {{error}}\"\n", "        pass\n")
    (tmp_path / "lookup.py").write_text(
        source.format(body="        texts.append(fetch(result['url']))", returned="texts"), encoding="utf-8")
    (tmp_path / "agent.py").write_text(
        "from lookup import lookup\n"
        "def notify(body):\n"
        "    outbox.send(body)\n"
        "agent = create_agent(model, tools=[lookup, notify])\n",
        encoding="utf-8",
    )
    assert not any(f.rule_id == "AGT006" for f in scan(tmp_path).findings)
