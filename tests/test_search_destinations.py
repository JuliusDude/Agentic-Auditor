import pytest

from auditor.scanner import scan


@pytest.mark.parametrize(("call", "source", "found"), [
    ("httpx.get(item['url'])", "TavilyClient()", True),
    ("httpx.get(item.get('url'))", "TavilyClient()", True),
    ("httpx.get(item['title'])", "TavilyClient()", False),
    ("httpx.get(item['url'])", "other", False),
    ("httpx.get('https://docs.invalid/', params={'ref': item['url']})", "TavilyClient()", False),
    ("httpx.get(allowed[item['url']])", "TavilyClient()", False),
    ("httpx.get('https://docs.invalid/?ref=' + quote(item['url']))", "TavilyClient()", False),
    ("httpx.get(allowed.get(item['url'], item['url']))", "TavilyClient()", True),
])
def test_tavily_search_destinations(tmp_path, call, source, found):
    (tmp_path / "agent.py").write_text(
        "import httpx\n"
        "from urllib.parse import quote\n"
        "from tavily import TavilyClient\n"
        f"client = {source}\n"
        "allowed = {'docs': 'https://docs.invalid/'}\n"
        "def search():\n"
        "    results = client.search('documentation')\n"
        "    for item in results.get('results', []):\n"
        f"        {call}\n"
        "agent = create_agent(model, tools=[search])\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [item.rule_id for item in result.findings] == (["AGT004"] if found else [])
    if found:
        assert [(step.kind, step.file, step.line) for step in result.findings[0].trace] == [
            ("source", "agent.py", 7), ("operation", "agent.py", 9),
        ]


@pytest.mark.parametrize("factory", ["create_agent", "create_deep_agent"])
def test_indexed_search_url_reaches_a_supported_helper(tmp_path, factory):
    (tmp_path / "agent.py").write_text(
        "import httpx\n"
        "from tavily import TavilyClient\n"
        "def fetch(url, timeout=10.0):\n"
        "    return httpx.get(url)\n"
        "def search():\n"
        "    result = TavilyClient().search('documentation')['results'][0]\n"
        "    fetch(result['url'])\n"
        "from deepagents import create_deep_agent\n"
        f"agent = {factory}(model, tools=[search])\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert result.diagnostics == (
        ["agent.py:9: unsupported agent SDK entry point: deepagents.create_deep_agent"]
        if factory == "create_deep_agent" else []
    )
    finding, = result.findings
    assert (finding.rule_id, finding.line) == ("AGT004", 4)
    assert [(step.kind, step.line) for step in finding.trace] == [("source", 6), ("helper", 7), ("operation", 4)]
