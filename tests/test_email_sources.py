import pytest

from auditor.scanner import scan


@pytest.mark.parametrize(("parse", "content", "linked"), [
    ("parse_email(raw, policy=policy.default)", "mail.get_body().get_content()[:40]", True),
    ("BytesParser(policy=policy.default).parsebytes(raw)", "mail['Subject']", True),
    ("parse_email(raw)", "mail.get('subject')", True),
    ("parse_email(raw)", "mail.get_payload(decode=True)", True),
    ("parse_email(raw)", "'unrelated local text'", False),
    ("parse_email(raw)", "mail['Date']", False),
    ("parse_email(b'Subject: Local\\n\\nNote')", "mail['Subject']", False),
    ("other.parsebytes(raw)", "mail['Subject']", False),
])
def test_email_content(tmp_path, parse, content, linked):
    (tmp_path / "inbox.py").write_text(
        "from email import message_from_bytes as parse_email, policy\n"
        "from email.parser import BytesParser\n"
        "def load(raw, other):\n"
        f"    mail = {parse}\n"
        f"    return {content}\n",
        encoding="utf-8",
    )
    (tmp_path / "agent.py").write_text(
        "from inbox import load\n"
        "def run(model, raw, other):\n"
        "    def notify(body):\n"
        "        outbox.send(body)\n"
        "    agent = create_agent(model, tools=[notify])\n"
        "    content = load(raw, other)\n"
        "    return agent.invoke({'messages': [{'content': content}]})\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [item.rule_id for item in result.findings] == (["AGT005", "AGT006"] if linked else ["AGT005"])
    if linked:
        origin, helper, *_ = result.findings[1].trace
        assert (origin.file, origin.line, origin.label) == ("inbox.py", 4, "Parsed email content")
        assert (helper.file, helper.line, helper.kind) == ("agent.py", 6, "helper")
