import pytest

from auditor.scanner import scan


@pytest.mark.parametrize(("upload", "extract", "linked"), [
    ("st.file_uploader('Notes')", "upload.read().decode('utf-8')", True),
    ("pick_file('Notes')", "decode_upload(upload)", True),
    ("st.file_uploader('Notes', accept_multiple_files=True)[0]", "upload.getvalue()", True),
    ("st.file_uploader('Notes')", "'unrelated local text'", False),
    ("st.file_uploader('Notes')", "upload.name", False),
    ("st.file_uploader('Notes')", "upload", False),
    ("open('local.txt', 'rb')", "upload.read().decode('utf-8')", False),
    ("other.file_uploader('Notes')", "upload.getvalue()", False),
])
def test_uploaded_file_content(tmp_path, upload, extract, linked):
    (tmp_path / "agent.py").write_text(
        "import streamlit as st\n"
        "from streamlit import file_uploader as pick_file\n"
        "def decode_upload(file):\n"
        "    return file.getvalue().decode('utf-8')\n"
        "async def run(model, other):\n"
        "    def notify(body):\n"
        "        outbox.send(body)\n"
        "    agent = create_agent(model, tools=[notify])\n"
        f"    upload = {upload}\n"
        "    if upload is None:\n"
        "        return\n"
        f"    content = {extract}\n"
        "    return await agent.ainvoke({'messages': [{'content': content}]})\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [item.rule_id for item in result.findings] == (["AGT005", "AGT006"] if linked else ["AGT005"])
    if linked:
        origin = result.findings[1].trace[0]
        assert (origin.file, origin.line, origin.label) == ("agent.py", 9, "Uploaded file content")
