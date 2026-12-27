"""Scan synthetic source strings. The fixtures are never imported or executed."""

import ast
from textwrap import indent

import pytest

from auditor.analysis import analyze


def tool_findings(body, *, imports="", params="value: str", tools="[action]"):
    source = (
        f"{imports}\n"
        f"def action({params}):\n"
        f"{indent(body, '    ')}\n"
        f"agent = create_agent(model, tools={tools})\n"
    )
    diagnostics = []
    findings = list(analyze("case.py", ast.parse(source), source, diagnostics))
    assert not diagnostics
    return findings


@pytest.mark.parametrize(("rule", "body", "severity"), [
    ("AGT001", "os.system(value)", "high"),
    ("AGT001", "command = f'echo {value}'\nsubprocess.run(command, shell=True)", "high"),
    ("AGT001", "program = [value, '--help']\nsubprocess.Popen(args=program)", "high"),
    ("AGT001", "subprocess.call(['fixed'], executable=value)", "high"),
    ("AGT001", "subprocess.run(['python', '-c', value], shell=False)", "high"),
    ("AGT001", "subprocess.run(['node', '-e', value])", "high"),
    ("AGT001", "subprocess.run(['/usr/bin/nodejs', '--eval', value])", "high"),
    ("AGT001", "subprocess.check_output(['node.exe', '-p', value])", "high"),
    ("AGT001", "return eval(value)", "high"),
    ("AGT001", "exec(value)", "high"),
    ("AGT002", "cursor.execute(f'SELECT {value}')", "high"),
    ("AGT002", "q = 'SELECT {}'.format(value)\nconn.execute(q)", "high"),
    ("AGT002", "db.execute(query='SELECT ' + value)", "high"),
    ("AGT002", "cur.executemany('SELECT %s' % value, rows)", "high"),
    ("AGT002", "q = 'SELECT '\nq += value\ncursor.executescript(q)", "high"),
    ("AGT003", "with open(value) as stream:\n    return stream.read()", "medium"),
    ("AGT003", "open(file=value, mode='r+')", "high"),
    ("AGT003", "path = Path('reports') / value\npath.write_text('done')", "high"),
    ("AGT003", "return pathlib.Path(value).read_bytes()", "medium"),
    ("AGT003", "os.open(value, os.O_RDONLY)", "medium"),
    ("AGT003", "os.open(value, os.O_WRONLY)", "high"),
    ("AGT003", "paths = {'a': 'fixed'}\npaths['a'] = value\nopen(paths['a'])", "medium"),
    ("AGT003", "paths = {'a': 'fixed'}\nopen(paths.get('b', value))", "medium"),
    ("AGT003", "mode = 'ab'\nPath(value).open(mode)", "high"),
    ("AGT003", "Path(value).unlink()", "high"),
    ("AGT003", "target = Path('cache') / value\ntarget.unlink(missing_ok=True)", "high"),
    ("AGT003", "p: str = os.path.join('docs', value)\nopen(p, 'r')", "medium"),
    ("AGT004", "return requests.get(value).text", "high"),
    ("AGT004", "url = f'https://{value}/'\nrequests.post(url=url, json=data)", "high"),
    ("AGT004", "httpx.request('GET', value)", "high"),
    ("AGT004", "if use_default:\n    value = 'https://example.invalid'\nrequests.get(value)", "high"),
    ("AGT004", "urllib.request.urlopen(urllib.request.Request(value))", "high"),
    ("AGT005", "mailer.send(value)", "high"),
])
def test_registered_tool_operation(rule, body, severity):
    finding, = tool_findings(body)
    assert finding.rule_id == rule
    assert finding.file == "case.py"
    assert finding.line == (3 if body.startswith("with ") else 3 + body.count("\n"))
    assert finding.severity == severity
    assert finding.verified is None and finding.suggested_fix is None
    assert finding.guidance
    if rule != "AGT005":
        assert [(step.kind, step.line) for step in finding.trace] == [
            ("parameter", 2), ("operation", finding.line),
        ]
    assert tool_findings(body, tools="[]") == []


@pytest.mark.parametrize("body", [
    "subprocess.run(['fixed', str(int(value))], shell=False)",
    "args = ['fixed', value]\nsubprocess.check_output(args)",
    "subprocess.run(['node', 'tool.js', value])",
    "subprocess.run(['node', '-E', value])",
    "subprocess.run(['fixed', '-e', value])",
    "os.spawnv(os.P_WAIT, 'fixed', ['fixed', value])",
    "if value in ('a.txt', 'b.txt'):\n    os.rename(value, 'archive.txt')",
    "os.makedirs('fixed', mode=int(value))",
    "subprocess.run(['fixed'], input=value)",
    "command = 'fixed'\nos.system(command)",
    "eval('42', {'x': value})",
    "cursor.execute('SELECT ?', (value,))",
    "statement = 'SELECT :x'\ncursor.execute(statement, {'x': value})",
    "q = f'SELECT {value}'\nq = 'SELECT 1'\ndb.execute(q)",
    "with open('fixed.txt', 'w') as stream:\n    stream.write(value)",
    "Path('fixed.txt').write_text(value)",
    "Path('fixed.txt').unlink()",
    "store.unlink()",
    "paths = {'report': 'report.txt'}\nopen(paths[value])",
    "paths = {'report': 'report.txt'}\nopen(paths.get(value, 'no-match.txt'))",
    "requests.get('https://example.invalid/', params={'q': value})",
    "if flag:\n    value = 'fixed'\nelse:\n    value = 'other'\nrequests.get(value)",
    "httpx.post(url='https://example.invalid/', data='fixed')",
    "requests.request(value, 'https://example.invalid/')",
    "urls = {'help': 'https://help.invalid/'}\nrequests.get(urls[value])",
    "logger.send(value)",
    "def other():\n    return eval(value)",
])
def test_restricted_or_unrelated_arguments(body):
    assert tool_findings(body) == []


@pytest.mark.parametrize(("imports", "body", "expected"), [
    ("import yaml", "yaml.load(value)", 1),
    ("import yaml", "yaml.load(value, Loader=yaml.Loader)", 1),
    ("import yaml", "yaml.load(value, yaml.UnsafeLoader)", 1),
    ("import yaml", "yaml.load_all(value, Loader=yaml.FullLoader)", 1),
    ("import yaml", "yaml.unsafe_load(value)", 1),
    ("import yaml", "yaml.full_load(stream=value)", 1),
    ("import yaml as y", "y.unsafe_load_all(value)", 1),
    ("from yaml import load, Loader", "load(value, Loader=Loader)", 1),
    ("class SafeLoader: pass\nimport yaml", "yaml.load(value, Loader=SafeLoader)", 1),
    ("import yaml", "yaml.safe_load(value)", 0),
    ("import yaml", "yaml.load(value, Loader=yaml.SafeLoader)", 0),
    ("import yaml", "yaml.load(value, yaml.CSafeLoader)", 0),
    ("import yaml", "yaml.load_all(value, Loader=yaml.BaseLoader)", 0),
    ("from yaml import load, SafeLoader as Safe", "load(value, Loader=Safe)", 0),
    ("import yaml", "yaml.unsafe_load('fixed: 1')", 0),
])
def test_yaml_loaders(imports, body, expected):
    findings = tool_findings(body, imports=imports)
    assert [(f.rule_id, f.evidence) for f in findings] == [
        ("AGT001", "Registered tool: Unsafe YAML deserialization")] * expected


def test_os_unlink_stays_a_deletion_review():
    # Plan A3: the Path.unlink write rule must not claim the os module function.
    assert [f.rule_id for f in tool_findings("os.unlink(value)", imports="import os")] == ["AGT005"]


@pytest.mark.parametrize(("imports", "body", "rule"), [
    ("import subprocess as sp", "sp.run(value)", "AGT001"),
    ("from os import system as launch", "launch(value)", "AGT001"),
    ("", "from pathlib import Path as File\nFile(value).read_text()", "AGT003"),
    ("import requests as client", "client.get(value)", "AGT004"),
    ("from httpx import get as fetch", "fetch(value)", "AGT004"),
    ("from urllib.request import urlopen", "urlopen(value)", "AGT004"),
])
def test_import_aliases(imports, body, rule):
    finding, = tool_findings(body, imports=imports)
    assert finding.rule_id == rule


@pytest.mark.parametrize("annotation", [
    "ToolRuntime", "ToolRuntime[Context]", "'ToolRuntime'", "RunnableConfig",
    "Annotated[str, InjectedToolArg]", "Annotated[str, InjectedState('path')]",
])
def test_injected_context_excluded(annotation):
    assert tool_findings("open(value)", params=f"value: {annotation}") == []


def test_keyword_only_input_is_distinct_from_injected_state():
    finding, = tool_findings("open(state.path)\nopen(value)",
                             params="state: ToolRuntime, *, value: str")
    assert (finding.rule_id, finding.line) == ("AGT003", 4)
