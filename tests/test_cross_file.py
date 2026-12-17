from pathlib import Path
import re
import subprocess
import sys

import pytest

from auditor.cli import main
from auditor.scanner import scan


def write_project(root: Path, files: dict[str, str]) -> None:
    for name, source in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")


@pytest.mark.parametrize(("binding", "tool"), [
    ("from pkg.tools import read as lookup", "lookup"),
    ("from .tools import read", "read"),
    ("from . import tools as helpers", "helpers.read"),
    ("import pkg.tools", "pkg.tools.read"),
    ("import pkg.tools as helpers", "helpers.read"),
    ("from pkg import lookup", "lookup"),
])
def test_registered_imports_produce_locations_in_both_modules(tmp_path, binding, tool):
    write_project(tmp_path, {
        "pkg/__init__.py": "from .tools import read as lookup\n",
        "pkg/tools.py": "from io import open as read_file\ndef read(name):\n    return read_file(name).read()\n",
        "pkg/agent.py": f"{binding}\nbot = create_agent(model, tools=[{tool}])\n"
                        "bot.invoke({'messages': [{'content': requests.get(endpoint).text}]})\n",
    })
    result = scan(tmp_path)
    assert not result.diagnostics
    findings = {item.rule_id: item for item in result.findings}
    assert findings.keys() == {"AGT003", "AGT006"}
    operation, flow = findings["AGT003"], findings["AGT006"]
    assert (operation.rule_id, operation.file, operation.line) == ("AGT003", "pkg/tools.py", 3)
    assert (flow.rule_id, flow.file, flow.line) == ("AGT006", "pkg/agent.py", 3)
    assert [(step.kind, step.file, step.line) for step in flow.trace[-2:]] == [
        ("registration", "pkg/agent.py", 2), ("operation", "pkg/tools.py", 3),
    ]


@pytest.mark.parametrize(("files", "message"), [
    ({"tools.py": "def read(x): return open(x)", "src/tools.py": "def read(x): return x"},
     "ambiguous registered tool module: tools"),
    ({"tools.py": "from other import read", "other.py": "from tools import read"},
     "unresolved registered tool"),
    ({"tools.py": "def read(x): return open(x)\nread = None"}, "unresolved registered tool"),
])
def test_unresolved_imports_are_partial_and_keep_local_results(tmp_path, files, message):
    write_project(tmp_path, {
        "agent.py": "from tools import read\ndef notify(x):\n    outbox.send(x)\n"
                    "bot = create_agent(model, tools=[read, notify])\n",
        **files,
    })
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert result.diagnostics == [f"agent.py:4: {message}"]
    assert [item.rule_id for item in result.findings] == ["AGT005"]


def test_cross_file_helpers_preserve_source_call_and_operation_locations(tmp_path):
    write_project(tmp_path, {
        "pkg/agent.py": "from .tool import read\nfrom .source import page\n"
                        "bot = create_agent(model, tools=[read])\n"
                        "bot.invoke({'messages': [{'content': page()}]})\n",
        "pkg/tool.py": "def read(name):\n    from .operation import load as read_local\n    return read_local(name=name)\n",
        "pkg/operation.py": "def load(name):\n    return open(name).read()\n",
        "pkg/source.py": "from requests import get as fetch\ndef page():\n    return fetch(address).text\n",
    })
    result = scan(tmp_path)
    assert not result.diagnostics
    findings = {finding.rule_id: finding for finding in result.findings}
    operation = findings["AGT003"]
    assert (operation.file, operation.line, operation.suggested_fix) == ("pkg/operation.py", 2, None)
    assert [(s.kind, s.file, s.line) for s in operation.trace] == [
        ("parameter", "pkg/tool.py", 1), ("helper", "pkg/tool.py", 3),
        ("operation", "pkg/operation.py", 2),
    ]
    assert [(s.kind, s.file, s.line) for s in findings["AGT006"].trace] == [
        ("source", "pkg/source.py", 3), ("helper", "pkg/agent.py", 4),
        ("message", "pkg/agent.py", 4), ("invoke", "pkg/agent.py", 4),
        ("registration", "pkg/agent.py", 3), ("helper", "pkg/tool.py", 3),
        ("operation", "pkg/operation.py", 2),
    ]


def test_cross_file_helper_does_not_use_callers_imports(tmp_path):
    write_project(tmp_path, {
        "agent.py": "from pathlib import Path\nfrom helper import safe\nbot = create_agent(model, tools=[safe])\n",
        "helper.py": "from builtins import str as Path\ndef safe(name):\n    return Path(name)\n",
    })
    assert scan(tmp_path).exit_code == 0


def test_cross_file_helper_cycle_uses_shared_depth_limit(tmp_path):
    write_project(tmp_path, {
        "agent.py": "from a import call\ndef handle(x):\n    call(x)\n"
                    "    outbox.send(x)\nbot = create_agent(model, tools=[handle])\n",
        "a.py": "from b import repeat\ndef call(x):\n    return repeat(x)\n",
        "b.py": "from a import call\ndef repeat(x):\n    return call(x)\n",
    })
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert result.diagnostics == ["b.py:3: helper analysis limit reached"]
    assert [finding.rule_id for finding in result.findings] == ["AGT005"]


def test_cli_matches_equivalent_single_and_multi_file_paths(tmp_path):
    single, split = tmp_path / "single", tmp_path / "split"
    tool = "def read(name):\n    return load(name)\n"
    operation = "def load(name):\n    return open(name).read()\n"
    source = "def page():\n    return requests.get(address).text\n"
    agent = ("bot = create_agent(model, tools=[read])\n"
             "bot.invoke({'messages': [{'content': page()}]})\n")
    write_project(single, {"agent.py": operation + tool + source + agent})
    write_project(split, {
        "agent.py": "from tool import read\nfrom page import page\n" + agent,
        "tool.py": "from operation import load\n" + tool,
        "operation.py": operation,
        "page.py": source,
    })

    def run(root, name):
        graph = tmp_path / (name + ".dot")
        result = subprocess.run(
            [sys.executable, "-m", "auditor.cli", "scan", str(root), "--graph", str(graph)],
            check=False, capture_output=True, text=True, encoding="utf-8",
        )
        assert result.returncode == 1
        assert not result.stderr
        return result.stdout, graph.read_bytes()

    single_report, _ = run(single, "single")
    split_report, split_graph = run(split, "split")
    assert sorted(re.findall(r"^AGT\d+ +\w+", single_report, re.M)) == [
        "AGT003  MEDIUM", "AGT006  MEDIUM",
    ] == sorted(re.findall(r"^AGT\d+ +\w+", split_report, re.M))
    assert "AGT003  MEDIUM  operation.py:2" in split_report
    assert "AGT006  MEDIUM  agent.py:4" in split_report
    for label in ("External page text (page.py:2)", "Call to load (tool.py:3)",
                  "File read (operation.py:2)"):
        assert label.encode() in split_graph
    assert run(split, "split-repeat") == (split_report, split_graph)


def test_nested_roots_resolve_shared_package_and_relative_reexport(tmp_path, capsys):
    app_root = "apps/help-desk/src"
    shared_root = "libs/help-desk-shared/src"
    other_root = "libs/other/src"
    write_project(tmp_path, {
        f"{app_root}/assistant/__init__.py": "",
        f"{app_root}/assistant/agent.py": (
            "from shared import lookup\nbot = create_agent(model, tools=[lookup])\n"
        ),
        f"{shared_root}/shared/__init__.py": "from .lookup import lookup\n",
        f"{shared_root}/shared/lookup.py": "def lookup(path):\n    return open(path)\n",
        f"{other_root}/shared/__init__.py": "def lookup(path):\n    return 'local'\n",
    })
    assert scan(tmp_path).diagnostics == [f"{app_root}/assistant/agent.py:2: unresolved registered tool"]
    args = ["scan", str(tmp_path), "--source-root", app_root, "--source-root", shared_root]
    assert main(args) == 1
    output = capsys.readouterr().out
    assert f"AGT003  MEDIUM  {shared_root}/shared/lookup.py:2" in output

    assert main([*args, "--source-root", other_root]) == 2
    assert "ambiguous registered tool module: shared" in capsys.readouterr().out


@pytest.mark.parametrize("root", ["../outside", "/outside", "C:outside", r"C:\outside"])
def test_invalid_source_root_retains_findings(tmp_path, root):
    write_project(tmp_path, {
        "agent.py": "def notify(body):\n    outbox.send(body)\nbot = create_agent(model, tools=[notify])\n",
    })
    result = scan(tmp_path, source_roots=[root])
    assert result.exit_code == 2
    assert result.diagnostics == ["Source roots must be relative paths within the scan directory"]
    assert [item.rule_id for item in result.findings] == ["AGT005"]
