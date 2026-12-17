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
