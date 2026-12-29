import json
from pathlib import Path
import shutil
import subprocess

import pytest

from auditor.cli import main
from auditor.detectors import secrets
from auditor.report import render
from auditor.scanner import scan


HERE = Path(__file__).parent
DEMO = HERE.parent / "demo"
BASELINE = DEMO / "victim_agent"
EXPECTED = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
SOURCE = (BASELINE / "support.py").read_text(encoding="utf-8")
KEY = json.loads((BASELINE / "mcp.json").read_text())["mcpServers"]["synthetic"]["env"]["API_KEY"]


def check(result, variant):
    assert not result.diagnostics
    assert result.exit_code == 1
    assert all(item.verified is None for item in result.findings)
    assert [[item.rule_id, item.severity, item.file, item.line, [s.line for s in item.trace]]
            for item in result.findings] == EXPECTED[variant]


def test_baseline_and_reviewed_patch(tmp_path):
    target = tmp_path / "copy with spaces"
    shutil.copytree(BASELINE, target)
    result = scan(target)
    check(result, "baseline")
    assert [s.kind for s in result.findings[-1].trace] == [
        "source", "message", "invoke", "registration", "operation",
    ]
    assert KEY not in repr(result)
    assert (target / "support.py").read_text() == SOURCE
    patch = result.findings[1].suggested_fix
    assert patch and KEY not in patch
    # Only this test applies a preview, and only inside a disposable fixture.
    subprocess.run(["git", "apply", "--unidiff-zero", "-"], input=patch.encode(),
                   cwd=target, check=True)
    assert (target / "support.py").read_text() == (DEMO / "guarded/support.py").read_text()
    revised = scan(target)
    check(revised, "guarded")
    check(scan(DEMO / "guarded"), "guarded")
    assert (target / "mcp.json").read_bytes() == (DEMO / "guarded/mcp.json").read_bytes()
    assert "guard" in revised.findings[-1].explanation
    assert not any(f.suggested_fix for f in revised.findings)


def test_unrelated_agent_has_no_linked_flow():
    check(scan(HERE / "fixtures"), "separate_agents")


def test_nested_send_signals_incomplete_coverage(tmp_path):
    nested = SOURCE.replace("outbox.send(recipient, body)", "if body:\n            outbox.send(recipient, body)")
    (tmp_path / "nested.py").write_text(nested)
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert "unsupported nested send" in result.diagnostics[0]


def test_missing_root_and_empty_directory(tmp_path):
    assert scan(tmp_path / "absent").exit_code == 2
    assert scan(tmp_path).exit_code == 2


def test_withhold_preview_when_source_contains_a_secret(tmp_path):
    (tmp_path / "support.py").write_text(SOURCE + f'\nAPI_KEY = "{KEY}"\n')
    result = scan(tmp_path)
    assert not result.diagnostics
    assert {f.rule_id for f in result.findings} == {"AGT005", "AGT006", "AGT007"}
    assert all(f.suggested_fix is None for f in result.findings)
    assert KEY not in render(result, show_fixes=True)


@pytest.mark.parametrize(("before", "after", "expected"), [
    # An unregistered tool keeps its own AGT005 finding (section 22.2).
    ("tools=[send_email]", "tools=[]", ["AGT005"]),
    ("{page}", "literal", ["AGT005"]),
    ("    message =", "    page = 'constant'\n    message =", ["AGT005"]),
    ("{page}", "<data>{page}</data>", ["AGT005", "AGT006"]),
    ("outbox.send", "logger.send", []),
    ("    support_agent =", "    actions = [send_email]\n    support_agent =", ["AGT005", "AGT006"]),
])
def test_path_matching(tmp_path, before, after, expected):
    text = SOURCE.replace(before, after)
    if "actions =" in after:
        text = text.replace("tools=[send_email]", "tools=actions")
    text = text.replace("support_agent", "helper").replace("page", "ticket")
    (tmp_path / "other.py").write_text("\n\n" + text)
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [item.rule_id for item in result.findings] == expected
    if "AGT006" in expected:
        assert result.findings[-1].trace[2].label == "Input to helper"


def test_untrusted_confirmation_is_not_a_guard(tmp_path):
    guarded = (DEMO / "guarded/support.py").read_text()
    (tmp_path / "bot.py").write_text(
        guarded.replace("body: str)", "body: str, approved: bool)")
        .replace("approvals.consume(recipient, body)", "approved")
    )
    result = scan(tmp_path)
    assert [f.rule_id for f in result.findings] == ["AGT005", "AGT006"]
    assert not result.findings[0].suggested_fix


def test_redacted_stable_cli_and_no_overwrite(tmp_path, capsys):
    report = tmp_path / "report.md"
    args = ["scan", str(BASELINE), "--show-fixes"]
    assert main(args + ["--markdown", str(report)]) == 1
    output = capsys.readouterr()
    body = report.read_text(encoding="utf-8")
    assert KEY not in output.out + output.err + body
    assert "[REDACTED]" in output.out and output.out in body
    assert main(args) == 1
    assert capsys.readouterr().out == output.out
    assert main(args + ["--markdown", str(report)]) == 2
    assert report.read_text(encoding="utf-8") == body


def test_never_imports_target_or_scans_excluded_directory(tmp_path):
    (tmp_path / "app.py").write_text('raise RuntimeError("executed")')
    (tmp_path / ".env").write_text("API_KEY=")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv/bad.py").write_text("invalid syntax")
    result = scan(tmp_path)
    assert (result.scanned, result.excluded, result.exit_code) == (2, 1, 0)


def test_partial_scan_retains_independent_results(tmp_path):
    (tmp_path / "a.py").write_text(f'API_KEY = "{KEY}"\nif (')
    (tmp_path / "b.py").write_text("bot = create_agent(model, tools=lookup())")
    (tmp_path / "c.py").write_bytes(b"\xff")
    (tmp_path / "d.py").write_text(" " * 512)
    result = scan(tmp_path, max_bytes=256)
    assert result.exit_code == 2
    assert [f.rule_id for f in result.findings] == ["AGT007"]
    assert len(result.diagnostics) == 4
    assert KEY not in render(result)


def test_backend_failure_retains_independent_mcp_and_tool_findings(monkeypatch):
    def failed(*args):
        raise RuntimeError(KEY)

    monkeypatch.setattr(secrets, "detect", failed)
    result = scan(BASELINE)
    assert result.exit_code == 2
    assert [f.rule_id for f in result.findings] == ["AGT007", "AGT005", "AGT006"]
    assert all(f.suggested_fix is None for f in result.findings)
    assert KEY not in render(result, show_fixes=True)
