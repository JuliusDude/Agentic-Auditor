import pytest

from auditor.scanner import scan


@pytest.mark.parametrize(("body", "linked"), [
    ("docs = finder.invoke(query)\n"
     "context = '\\n'.join(doc.page_content for doc in docs)\n"
     "return agent.invoke({'messages': [{'content': context}]})", True),
    ("docs = await finder.ainvoke(query)\n"
     "return await agent.ainvoke({'messages': [{'content': docs[0].page_content}]})", True),
    ("docs = finder.invoke(query)\n"
     "reader = create_agent(model, tools=[])\n"
     "reader.invoke({'messages': [{'content': docs}]})\n"
     "return agent.invoke({'messages': [{'content': 'local'}]})", False),
    ("finder.invoke(query)\n"
     "return agent.invoke({'messages': [{'content': 'local'}]})", False),
    ("finder = other\n"
     "return agent.invoke({'messages': [{'content': finder.invoke(query)}]})", False),
    ("docs = finder.ainvoke(query)\n"
     "return agent.invoke({'messages': [{'content': docs}]})", False),
])
def test_retrieved_content_reaches_only_the_receiving_agent(tmp_path, body, linked):
    source = (
        "from langchain_core.vectorstores import VectorStoreRetriever as Retriever\n"
        "async def run(model, vectorstore, query, other):\n"
        "    def notify(body):\n"
        "        outbox.send(body)\n"
        "    agent = create_agent(model, tools=[notify])\n"
        "    index = Retriever(vectorstore=vectorstore)\n"
        "    finder = index\n"
        + "".join("    " + line + "\n" for line in body.splitlines())
    )
    (tmp_path / "agent.py").write_text(source, encoding="utf-8")
    result = scan(tmp_path)
    assert not result.diagnostics
    expected = ["AGT005", "AGT006"] if linked else ["AGT005"]
    assert [finding.rule_id for finding in result.findings] == expected
    if linked:
        source_step = result.findings[1].trace[0]
        assert (source_step.file, source_step.line, source_step.label) == (
            "agent.py", 8, "Retrieved document content",
        )
