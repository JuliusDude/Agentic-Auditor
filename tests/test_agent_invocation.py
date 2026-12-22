from pathlib import Path

import pytest

from auditor.scanner import scan


SUPPORT = Path(__file__).parents[1] / "demo/victim_agent/support.py"


@pytest.mark.parametrize("statement", [
    'return await support_agent.ainvoke({"messages": [message]})',
    'await support_agent.ainvoke(input={"messages": [message]})',
    'response = await support_agent.ainvoke({"messages": [message]})',
])
def test_async_invocation_has_same_findings_and_trace_as_sync(tmp_path, statement):
    path = tmp_path / "support.py"
    source = SUPPORT.read_text(encoding="utf-8")
    path.write_text(source, encoding="utf-8")
    baseline = scan(tmp_path)
    assert not baseline.diagnostics
    assert [finding.rule_id for finding in baseline.findings] == ["AGT005", "AGT006"]

    source = source.replace("def run(", "async def run(").replace(
        'return support_agent.invoke({"messages": [message]})', statement,
    )
    path.write_text(source, encoding="utf-8")
    result = scan(tmp_path)
    assert not result.diagnostics
    assert result.findings == baseline.findings


def test_async_invocation_preserves_agent_identity(tmp_path):
    source = SUPPORT.read_text(encoding="utf-8").replace("def run(", "async def run(")
    source = source.replace(
        '    return support_agent.invoke({"messages": [message]})',
        '    reader = create_agent(model=model, tools=[])\n'
        '    await reader.ainvoke({"messages": [message]})\n'
        '    return await support_agent.ainvoke({"messages": [{"content": "local"}]})',
    )
    (tmp_path / "support.py").write_text(source, encoding="utf-8")
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [finding.rule_id for finding in result.findings] == ["AGT005"]


@pytest.mark.parametrize(("bindings", "receiver", "linked"), [
    ("alias = support_agent", "alias", True),
    ("alias = support_agent\n    alias = object()", "alias", False),
    ("alias = support_agent\n    support_agent = reader", "alias", True),
    ("alias = support_agent\n    alias = reader", "alias", False),
    ("alias = reader\n    reader = support_agent", "alias", False),
    ("alias = reader", "support_agent", True),
])
def test_agent_aliases_preserve_binding_identity(tmp_path, bindings, receiver, linked):
    source = SUPPORT.read_text(encoding="utf-8").replace(
        '    return support_agent.invoke({"messages": [message]})',
        '    reader = create_agent(model=model, tools=[])\n'
        f'    {bindings}\n'
        f'    return {receiver}.invoke({{"messages": [message]}})',
    )
    (tmp_path / "support.py").write_text(source, encoding="utf-8")
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [finding.rule_id for finding in result.findings] == (
        ["AGT005", "AGT006"] if linked else ["AGT005"]
    )
    if linked:
        trace = result.findings[1].trace
        assert next(step.line for step in trace if step.kind == "registration") == 14


@pytest.mark.parametrize(("statement", "line", "diagnostic"), [
    ('return support_agent.stream({"messages": [message]})', 17, "unsupported agent invocation: stream"),
    ('return process(support_agent.invoke({"messages": [message]}))', 17, "unsupported agent invocation: invoke"),
    ('if message:\n        return await support_agent.ainvoke(message)', 18, "unsupported agent invocation: ainvoke"),
    ('return support_agent.invoke(**options)', 17, "unresolved agent invocation input: invoke"),
    ('return wrap(create_agent(model=model, tools=[]))', 17, "unsupported agent registration"),
])
def test_unsupported_agent_usage_reports_partial_scan(tmp_path, statement, line, diagnostic):
    source = SUPPORT.read_text(encoding="utf-8")
    source = source.replace("def run(", "async def run(").replace(
        'return support_agent.invoke({"messages": [message]})', statement,
    )
    (tmp_path / "support.py").write_text(source, encoding="utf-8")
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert result.diagnostics == [f"support.py:{line}: {diagnostic}"]
    assert [finding.rule_id for finding in result.findings] == ["AGT005"]


@pytest.mark.parametrize(("source", "symbol"), [
    ("from langgraph.graph import StateGraph as Graph\ngraph = wrap(Graph(State))", "langgraph.graph.StateGraph"),
    ("import deepagents as sdk\nagent = sdk.create_deep_agent()", "deepagents.create_deep_agent"),
    ("import agents\nagent = agents.Runner.run_streamed(bot, prompt)", "agents.Runner.run_streamed"),
    ("from agents import Runner as R\nresult = R.run_sync(agent, 'review')", "agents.Runner.run_sync"),
    ("from pydantic_ai import Agent as Bot\nreturn_agent(Bot[Deps, str](model))", "pydantic_ai.Agent"),
])
def test_unsupported_sdk_entry_points_report_partial_scan(tmp_path, source, symbol):
    (tmp_path / "agent.py").write_text(source, encoding="utf-8")
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert result.diagnostics == [f"agent.py:2: unsupported agent SDK entry point: {symbol}"]
    assert not result.findings


@pytest.mark.parametrize("source", [
    "from pydantic_ai import Agent\nvalue = 1",
    "import agents\nagents = proxy\nagent = agents.Agent()",
    "from pydantic_ai import Agent\nclass Agent: pass\nagent = Agent()",
    "from agents import Agent\nagent = Agent()",
    "agent = create_agent(model, tools=[])",
])
def test_unsupported_sdk_clean_controls(tmp_path, source):
    (tmp_path / "agent.py").write_text(source, encoding="utf-8")
    if source.startswith("from agents import"):
        (tmp_path / "agents.py").write_text("class Agent: pass\n", encoding="utf-8")
    result = scan(tmp_path)
    assert result.exit_code == 0
    assert not result.diagnostics
