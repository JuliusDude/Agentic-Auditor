"""Section 22.3: code in skipped locations, windowed scripts and notebooks."""

import json

import pytest

from auditor.notebook import notebook_source
from auditor.scanner import scan


TOOL = ("import os\nfrom langchain.agents import create_agent\nfrom langchain_core.tools import tool\n"
        "@tool\ndef t(arg: str):\n    os.system(arg)\nagent = create_agent('m', tools=[t])\n")


def notebook(*cells, nbformat=4):
    return json.dumps({"nbformat": nbformat, "nbformat_minor": 5, "metadata": {},
                       "cells": [{"cell_type": kind, "source": source} for kind, source in cells]})


@pytest.mark.parametrize("directory, partial", [
    ("build", True), ("dist", True), ("Build", True),
    (".venv", False), ("node_modules", False), ("__pycache__", False),
])
def test_skipped_directories(tmp_path, directory, partial):
    (tmp_path / "ok.py").write_text("x = 1\n")
    (tmp_path / directory / "pkg").mkdir(parents=True)
    (tmp_path / directory / "pkg" / "agent.py").write_text(TOOL)
    result = scan(tmp_path)
    assert directory in result.skipped
    assert any("skipped directory contains Python files" in d for d in result.diagnostics) is partial
    assert result.status() == (2 if partial else 0)


def test_build_without_python_stays_complete(tmp_path):
    (tmp_path / "ok.py").write_text("x = 1\n")
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "pkg-1.0.tar.gz").write_bytes(b"\0")
    assert scan(tmp_path).status() == 0


def test_include_dir_scans_build(tmp_path):
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "agent.py").write_text(TOOL)
    result = scan(tmp_path, include_dirs=["build"])
    assert not result.diagnostics and [f.rule_id for f in result.findings] == ["AGT001"]


def test_pyw_is_python(tmp_path):
    (tmp_path / "agent.pyw").write_text(TOOL)
    assert [(f.rule_id, f.file, f.line) for f in scan(tmp_path).findings] == [("AGT001", "agent.pyw", 6)]


def test_notebook_code_cells(tmp_path):
    (tmp_path / "agent.ipynb").write_text(notebook(
        ("markdown", "# Notes\n`os.system(x)` here is prose"),
        ("code", ["%pip install langchain\n", "!ls\n"]),
        ("code", TOOL.splitlines(True)),
    ))
    result = scan(tmp_path)
    assert not result.diagnostics
    finding, = result.findings
    # Header and two commented magics, then the second cell's header.
    assert (finding.rule_id, finding.file, finding.line) == ("AGT001", "agent.ipynb", 10)


def test_notebook_extraction_keeps_lines():
    text = notebook(("code", "%%bash\necho hi"), ("code", "x = 1\n  !pwd\ny = 2"), ("raw", "os.system(x)"))
    assert notebook_source(text) == "# In[1]:\n# %%bash\n# echo hi\n# In[2]:\nx = 1\n#   !pwd\ny = 2\n"


def test_notebook_credentials_in_code_cells(tmp_path):
    key = "sk-proj-" + "Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4zAb7cDe0fGh3iJk"
    (tmp_path / "keys.ipynb").write_text(notebook(("code", f'OPENAI_API_KEY = "{key}"\n')))
    result = scan(tmp_path)
    assert [(f.rule_id, f.line) for f in result.findings] == [("AGT007", 2)]


@pytest.mark.parametrize("text", ["not json", notebook(("code", "x = 1"), nbformat=3), json.dumps([1])])
def test_invalid_notebooks_are_partial(tmp_path, text):
    (tmp_path / "ok.py").write_text("x = 1\n")
    (tmp_path / "bad.ipynb").write_text(text)
    result = scan(tmp_path)
    assert "bad.ipynb: unsupported or invalid notebook" in result.diagnostics
    assert result.status() == 2


def test_notebooks_are_not_importable(tmp_path):
    (tmp_path / "helpers.ipynb").write_text(notebook(("code", "import os\ndef run(c):\n    os.system(c)\n")))
    (tmp_path / "agent.py").write_text(
        "from langchain.agents import create_agent\nfrom helpers import run\n"
        "agent = create_agent('m', tools=[run])\n")
    assert any("unresolved registered tool" in d for d in scan(tmp_path).diagnostics)
