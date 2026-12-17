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
