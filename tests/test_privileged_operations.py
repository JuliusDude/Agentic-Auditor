import pytest

from auditor.scanner import scan


@pytest.mark.parametrize(("operation", "guard", "guarded"), [
    ("os.remove(path)", None, False),
    ("os.remove(path)", "os.remove", True),
    ("os.remove(path)", "os.unlink", False),
    ("os.remove(path)", "other-target", False),
    ("os.remove(path=path)", "os.remove", True),
    ("os.remove(path, dir_fd=descriptor)", "os.remove", False),
    ("delete_file(path)", "os.unlink", True),
    ("os.rmdir(path)", "os.rmdir", True),
    ("shutil.rmtree(path)", "shutil.rmtree", True),
    ("os.remove('fixed.txt')", None, False),
    ("os.remove(path)", "log-only", False),
])
def test_deletion_approval(tmp_path, operation, guard, guarded):
    before = ""
    if guard == "other-target":
        before = "    if not approvals.consume('os.remove', other):\n        return\n"
    elif guard == "log-only":
        before = "    if not approvals.consume('os.remove', path):\n        print('denied')\n"
    elif guard is not None:
        before = f"    if not approvals.consume({guard!r}, path):\n        return\n"
    (tmp_path / "agent.py").write_text(
        "import os\n"
        "import requests\n"
        "import shutil\n"
        "from os import unlink as delete_file\n"
        "def remove(path, other, descriptor):\n"
        f"{before}"
        f"    return {operation}\n"
        "agent = create_agent(model, tools=[remove])\n"
        "agent.invoke({'messages': [{'content': requests.get(address).text}]})\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    assert [item.rule_id for item in result.findings] == (["AGT006"] if guarded else ["AGT005", "AGT006"])
    linked = result.findings[-1]
    assert linked.severity == ("medium" if guarded else "high")
    assert linked.trace[-1].label == "File or directory deletion"


def test_deletion_ignores_other_objects_and_unregistered_functions(tmp_path):
    (tmp_path / "agent.py").write_text(
        "import os\n"
        "def unused(path):\n"
        "    os.remove(path)\n"
        "def remove(other, value):\n"
        "    other.remove(value)\n"
        "agent = create_agent(model, tools=[remove])\n",
        encoding="utf-8",
    )
    result = scan(tmp_path)
    assert not result.diagnostics
    assert not result.findings
