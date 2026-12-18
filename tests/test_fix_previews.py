"""Only apply patches to disposable, synthetic files. Never execute the scanned code."""

import ast
import sqlite3
import subprocess
from unittest.mock import Mock, mock_open

import pytest

from auditor.report import render
from auditor.scanner import scan
from auditor.detectors import secrets


CASES = [
    ("AGT001", "subprocess", "commands = {'clock': 'date', 'identity': 'whoami'}",
     "subprocess.run(commands.get(item, item), shell=True)",
     "subprocess.run([commands[item]], shell=False)"),
    ("AGT002", "sqlite3", "db = sqlite3.connect(':memory:')",
     '''db.execute(f"SELECT title FROM books WHERE author = '{item}'")''',
     """db.execute('SELECT title FROM books WHERE author = ?', (item,))"""),
    ("AGT003", "os", "files = {'summary': 'reports/summary.txt'}",
     "open(files.get(item, item))", "open(files[item])"),
    ("AGT004", "requests", "sites = {'docs': 'https://docs.invalid/start'}",
     "requests.get(sites.get(item, item))", "requests.get(sites[item], allow_redirects=False)"),
    ("AGT004", "httpx", "sites = {'home': 'https://example.invalid'}",
     "httpx.get(sites.get(item, item))", "httpx.get(sites[item], follow_redirects=False)"),
]


def fixture(module, policy, call):
    return (f"import {module}\n"
            "def lookup(item: str):\n"
            f"    {policy}\n"
            f"    return {call}\n"
            "agent = create_agent(model, tools=[lookup])\n")


@pytest.mark.parametrize("rule,module,policy,call,revised", CASES)
def test_reviewable_patch_applies_and_rescans(tmp_path, rule, module, policy, call, revised):
    path = tmp_path / "agent.py"
    initial = fixture(module, policy, call)
    path.write_bytes(initial.encode())
    result = scan(tmp_path)
    finding, = result.findings
    assert not result.diagnostics
    assert (finding.rule_id, finding.line) == (rule, 4)
    patch = finding.suggested_fix
    assert patch and policy not in patch
    assert path.read_bytes() == initial.encode()
    assert patch not in render(result)
    for markdown in (False, True):
        rendered = render(result, markdown=markdown, show_fixes=True)
        assert patch in rendered
        assert "demo approval" not in rendered
    subprocess.run(["git", "apply", "--unidiff-zero", "-"], cwd=tmp_path,
                   input=patch.encode(), check=True)
    assert path.read_text() == fixture(module, policy, revised)
    assert scan(tmp_path).exit_code == 0
    check_approved_lookup(module, policy, revised)


def check_approved_lookup(module, policy, revised):
    # Compile only the reviewed test constants after exact patch equality.
    function = ast.parse(fixture(module, policy, revised)).body[1]
    client = Mock()
    reader = mock_open(read_data="quarterly summary")
    namespace = {module: client, "open": reader}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "<reviewed fixture>", "exec"), namespace)
    lookup = namespace["lookup"]
    if module == "subprocess":
        assert lookup("clock") is client.run.return_value
        client.run.assert_called_once_with(["date"], shell=False)
    elif module == "sqlite3":
        database = sqlite3.connect(":memory:")
        try:
            database.execute("CREATE TABLE books (title TEXT, author TEXT)")
            database.execute("INSERT INTO books VALUES (?, ?)", ("Book", "O'Brien"))
            client.connect.return_value = database
            assert lookup("O'Brien").fetchall() == [("Book",)]
        finally:
            database.close()
    elif module == "os":
        assert lookup("summary").read() == "quarterly summary"
        reader.assert_called_once_with("reports/summary.txt")
    elif module == "requests":
        assert lookup("docs") is client.get.return_value
        client.get.assert_called_once_with("https://docs.invalid/start", allow_redirects=False)
    else:
        assert module == "httpx"
        assert lookup("home") is client.get.return_value
        client.get.assert_called_once_with("https://example.invalid", follow_redirects=False)


@pytest.mark.parametrize("rule,module,policy,call", [
    ("AGT001", "subprocess", "commands = {'task': 'tool --flag'}",
     "subprocess.run(commands.get(item, item), shell=True)"),
    ("AGT001", "subprocess", "commands = {'task': 'tool'}",
     "subprocess.run(commands.get(item, item), shell=True, check=True)"),
    ("AGT002", "other", "db = other.connect()",
     '''db.execute(f"SELECT title FROM books WHERE author = '{item}'")'''),
    ("AGT002", "sqlite3", "db = sqlite3.connect(':memory:')",
     '''db.execute(f"SELECT * FROM {item}")'''),
    ("AGT002", "sqlite3", "db = sqlite3.connect(':memory:')",
     '''db.execute(f"SELECT title FROM books WHERE author = '{item!r}'")'''),
    ("AGT003", "os", "files = {'summary': item}", "open(files.get(item, item))"),
    ("AGT003", "os", "files = {'summary': 'a.txt'}", "open(item)"),
    ("AGT003", "os", "files = {'summary': 'a.txt'}", "open(files.get(item, item))  # keep"),
    ("AGT004", "requests", "sites = {'docs': 'http://docs.invalid'}",
     "requests.get(sites.get(item, item))"),
    ("AGT004", "httpx", "sites = {'docs': 'https://docs.invalid'}",
     "httpx.get(sites.get(item, item), headers=headers)"),
])
def test_uncertain_changes_keep_manual_guidance(tmp_path, rule, module, policy, call):
    (tmp_path / "agent.py").write_text(fixture(module, policy, call))
    result = scan(tmp_path)
    finding, = result.findings
    assert finding.rule_id == rule
    assert finding.guidance and finding.suggested_fix is None
    assert "Preview only" not in render(result, show_fixes=True)


@pytest.mark.parametrize("rule,module,policy,call,revised", CASES)
def test_credentials_disable_all_operation_previews(tmp_path, rule, module, policy, call, revised):
    synthetic = "zQ7xFg9aX4Hk2nT8sYp3"
    source = fixture(module, policy, call) + f'API_KEY = "{synthetic}"\n'
    (tmp_path / "agent.py").write_text(source)
    result = scan(tmp_path)
    assert {f.rule_id for f in result.findings} == {rule, "AGT007"}
    assert all(f.suggested_fix is None for f in result.findings)
    assert synthetic not in render(result, show_fixes=True)


def test_revised_file_screening_fails_closed(tmp_path, monkeypatch):
    rule, module, policy, call, _ = CASES[0]
    source = fixture(module, policy, call)
    (tmp_path / "agent.py").write_text(source)

    def reject_preview(file, text):
        if text != source:
            raise RuntimeError("internal verification detail")
        return []

    monkeypatch.setattr(secrets, "detect", reject_preview)
    result = scan(tmp_path)
    finding, = result.findings
    assert finding.rule_id == rule and finding.suggested_fix is None
    assert "internal verification detail" not in render(result, show_fixes=True)
