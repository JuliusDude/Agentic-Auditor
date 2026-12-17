import pytest

from auditor.scanner import scan


@pytest.mark.parametrize(("source", "message", "linked"), [
    ("ticket = repo.get_issue(number)", "ticket.body", True),
    ("ticket = repo.get_issue(number)", "ticket.title", True),
    ("ticket = repo.get_issue(number)", "ticket.number", False),
    ("ticket = repo.get_issue(number)", "'local'", False),
    ("repo = other\n    ticket = repo.get_issue(number)", "ticket.body", False),
])
def test_github_issue_content(tmp_path, source, message, linked):
    path = tmp_path / "agent.py"
    path.write_text(
        "from github import Github as Client\n"
        "def run(model, number, other):\n"
        "    def notify(body):\n"
        "        outbox.send(body)\n"
        "    agent = create_agent(model, tools=[notify])\n"
        "    repo = Client().get_repo(repository)\n"
        f"    {source}\n"
        f"    return agent.invoke({{'messages': [{{'content': {message}}}]}})\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [item.rule_id for item in result.findings] == (["AGT005", "AGT006"] if linked else ["AGT005"])
    if linked:
        origin = result.findings[1].trace[0]
        assert (origin.file, origin.line, origin.label) == ("agent.py", 7, "GitHub issue content")


@pytest.mark.parametrize(("field", "receiver", "linked"), [
    ("body", "writer", True),
    ("title", "writer", True),
    ("number", "writer", False),
    ("body", "reader", False),
])
def test_github_pull_request_content_keeps_source_file_and_agent(tmp_path, field, receiver, linked):
    (tmp_path / "source.py").write_text(
        "from github import Github\n"
        "def load(number):\n"
        "    return Github().get_repo(repository).get_pull(number)\n",
        encoding="utf-8",
    )
    (tmp_path / "agent.py").write_text(
        "from source import load\n"
        "async def run(model, number):\n"
        "    def notify(body):\n"
        "        outbox.send(body)\n"
        "    writer = create_agent(model, tools=[notify])\n"
        "    reader = create_agent(model, tools=[])\n"
        "    pull = load(number)\n"
        f"    return await {receiver}.ainvoke({{'messages': [{{'content': pull.{field}}}]}})\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [item.rule_id for item in result.findings] == (["AGT005", "AGT006"] if linked else ["AGT005"])
    if linked:
        trace = result.findings[1].trace
        assert (trace[0].file, trace[0].line, trace[0].label) == (
            "source.py", 3, "GitHub pull request content",
        )
        assert (trace[1].file, trace[1].line, trace[1].kind) == ("agent.py", 7, "helper")
        assert next(step.label for step in trace if step.kind == "invoke") == "Input to writer"
