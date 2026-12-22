import pytest

from auditor.scanner import scan


def analyze(root, source):
    (root / "agent.py").write_text("from pydantic_ai import Agent as Bot\n" + source)
    return scan(root)


@pytest.mark.parametrize("invocation", [
    "alias.run_sync(user_prompt=requests.get(url).text)",
    "await alias.run(requests.get(url).text)",
])
def test_instance_ownership_and_rebinding(tmp_path, invocation):
    result = analyze(tmp_path, f"""async def main():
    agent = Bot[Deps, str](model)
    alias = agent
    @agent.tool
    async def read(ctx, name):
        open(ctx)
        return open(name)
    agent = Bot(model)
    agent.run_sync(requests.get(url).text)
    {invocation}
""")
    assert not result.diagnostics
    assert [(f.rule_id, f.line) for f in result.findings] == [("AGT003", 8), ("AGT006", 11)]
    assert [(step.kind, step.line) for step in result.findings[-1].trace[-2:]] == [
        ("registration", 5), ("operation", 8),
    ]


def test_plain_decorator_uses_first_input_and_isolates_agents(tmp_path):
    result = analyze(tmp_path, """bot = Bot(model)
other = Bot(model)
@bot.tool_plain()
def read(name): return open(name)
other.run_sync(requests.get(url).text)
""")
    assert not result.diagnostics
    assert [f.rule_id for f in result.findings] == ["AGT003"]


@pytest.mark.parametrize("extra", [
    "other = Bot(model, tools=dynamic())",
    "bot.run_stream(prompt)",
    "bot.tool_plain(dynamic)",
    "other = Bot(model, toolsets=dynamic)",
])
def test_unsupported_keeps_registered_findings(tmp_path, extra):
    result = analyze(tmp_path, """bot = Bot(model)
@bot.tool_plain
def read(name): return open(name)
""" + extra)
    assert result.exit_code == 2
    assert [f.rule_id for f in result.findings] == ["AGT003"]


def test_nested_registration_does_not_leak(tmp_path):
    result = analyze(tmp_path, """bot = Bot(model)
def setup():
    @bot.tool_plain
    def read(name): return open(name)
bot.run_sync(requests.get(url).text)
""")
    assert [f.rule_id for f in result.findings] == ["AGT003"]


@pytest.mark.parametrize("guard", ["__name__ == '__main__'", "'__main__' == __name__"])
def test_main_guard(tmp_path, guard):
    result = analyze(tmp_path, f"""bot = Bot(model)
@bot.tool_plain
def read(name): return open(name)
if {guard}:
    data = requests.get(url).text
    bot.run_sync(data)
""")
    assert not result.diagnostics
    assert [f.rule_id for f in result.findings] == ["AGT003", "AGT006"]


def test_branch_isolation_and_partial_join(tmp_path):
    result = analyze(tmp_path, """bot = Bot(model)
@bot.tool_plain
def read(name): return open(name)
if condition:
    bot = Bot(model)
    bot.run_sync(requests.get(url).text)
else:
    with database() as db:
        bot.run_sync(requests.get(url).text)
""")
    assert result.exit_code == 2
    assert result.diagnostics == ["agent.py:5: conditional agent binding: bot"]
    assert [f.line for f in result.findings if f.rule_id == "AGT006"] == [10]


def test_nested_async_context(tmp_path):
    result = analyze(tmp_path, """bot = Bot(model)
@bot.tool_plain
def read(name): return open(name)
async def go():
    async with context() as resource:
        if ready:
            await bot.run(requests.get(url).text)
""")
    assert not result.diagnostics
    assert {f.rule_id for f in result.findings} == {"AGT003", "AGT006"}


@pytest.mark.parametrize("statement, expected", [
    ("cursor.execute(query)", ["AGT002", "AGT006"]),
    ("cursor.execute('SELECT ?', (query,))", []),
])
def test_dependency_keyword_binding(tmp_path, statement, expected):
    result = analyze(tmp_path, f"""class Store:
    async def lookup(self, *, query):
        return {statement}
class Deps:
    db: Store
bot = Bot(model, deps_type=Deps)
@bot.tool
async def search(ctx, text):
    return await ctx.deps.db.lookup(query=text)
bot.run_sync(requests.get(url).text)
""")
    assert not result.diagnostics
    assert sorted(f.rule_id for f in result.findings) == expected
    if expected:
        assert [s.line for s in result.findings[0].trace] == [9, 10, 4]


def test_unknown_dependency_is_partial(tmp_path):
    result = analyze(tmp_path, """bot = Bot(model)
@bot.tool
def search(ctx, text): return ctx.deps.db.lookup(text)
""")
    assert result.exit_code == 2
    assert "unresolved dependency" in result.diagnostics[0]


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("consumer", ["bot", "other"])
def test_instance_result_ownership(tmp_path, reverse, consumer):
    producer = "@bot.tool_plain\ndef page(): return requests.get(url).text\n"
    reader = f"@{consumer}.tool\ndef read(ctx, path): return open(path)\n"
    result = analyze(tmp_path, "bot = Bot(model)\nother = Bot(model)\n" +
                     (reader + producer if reverse else producer + reader))
    assert not result.diagnostics
    flows = [f for f in result.findings if f.rule_id == "AGT006"]
    assert len(flows) == int(consumer == "bot")
    if flows:
        assert [s.kind for s in flows[0].trace] == ["source", "tool_result", "registration", "operation"]
