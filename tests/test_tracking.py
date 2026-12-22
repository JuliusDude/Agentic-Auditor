import ast
from textwrap import indent

import pytest

from auditor.analysis import analyze


def inspect(body, *, setup="", params="value: str", invoke="", diagnostics=None):
    source = (f"{setup}\ndef handle({params}):\n{indent(body, '    ')}\n"
              f"bot = create_agent(model, tools=[handle])\n{invoke}")
    warnings = [] if diagnostics is None else diagnostics
    findings = list(analyze("bot.py", ast.parse(source), source, warnings))
    if diagnostics is None:
        assert not warnings
    return findings


@pytest.mark.parametrize("guard", [
    "if value not in ('red', 'blue'):\n    reject(value)",
    "if value not in directory:\n    return",
    "if value not in ('red', other):\n    raise KeyError",
    "if value not in ('red', 'blue'):\n    return\nvalue = raw",
    "if raw not in ('red', 'blue'):\n    return",
    "if value in ('red', 'blue'):\n    return",
])
def test_path_checks_must_be_static_and_dominate_the_same_path(guard):
    finding, = inspect(guard + "\nreturn open(value)", params="value, raw")
    assert finding.rule_id == "AGT003"


def test_path_restriction_is_local_to_path_operands():
    findings = inspect("if value not in {'a', 'b'}:\n    raise ValueError\n"
                       "Path(value).read_text()\nos.system(value)\nopen(value + other)", params="value, other")
    assert [f.rule_id for f in findings] == ["AGT001", "AGT003"]


@pytest.mark.parametrize("url", [
    "f'https://{enc(value)}.invalid/?x=y'",
    "f'https://fixed.invalid/{enc(value)}'",
    "f'https://fixed.invalid/?q={value}'",
    "f'https://fixed.invalid/?q={enc(value)}&other={value}'",
    "f'https://fixed.invalid/?q={enc(value, safe=extra)}'",
    "f'https://fixed.invalid/?q={other.quote_plus(value)}'",
])
def test_only_recognized_query_encoding_reduces_warning(url):
    finding, = inspect(f"httpx.get({url})", setup="from urllib.parse import quote_plus as enc")
    assert finding.rule_id == "AGT004"


def test_query_restriction_does_not_remove_other_risks():
    findings = inspect("safe = enc(value)\nurl = f'https://docs.invalid/?q={safe}'\n"
                       "requests.get(url)\nopen(url)", setup="from urllib.parse import quote_plus as enc")
    assert [f.rule_id for f in findings] == ["AGT003"]


@pytest.mark.parametrize("check", [
    "if not approvals.consume(value, who):\n    return",
    "if not approvals.consume(who, other):\n    return",
    "if not approvals.consume(who, value):\n    print('no')",
    "if not approvals.consume(who, value):\n    return\nvalue = other",
    "if not approvals.consume(who, value, extra):\n    return",
])
def test_approval_must_reject_the_exact_request(check):
    finding, = inspect(check + "\nmailer.send(who, value)", params="value, who, other")
    assert finding.rule_id == "AGT005"


def test_model_cannot_supply_approval_store():
    finding, = inspect("if not approvals.consume(who, value):\n    return\nmailer.send(who, value)",
                       params="value, approvals")
    assert finding.rule_id == "AGT005"


def test_authorization_retains_medium_capability_and_no_fix():
    assumption, flow = inspect("if not approvals.consume(who, value):\n    raise PermissionError\n"
                    "mailer.send(who, value)", invoke="bot.invoke({'messages': [{'content': requests.get(url).text}]})")
    assert assumption.severity == "low"
    assert (flow.rule_id, flow.severity, flow.suggested_fix) == ("AGT006", "medium", None)


def test_nested_source_and_tool_helpers_have_call_site_traces():
    setup = """from requests import Session
session = Session()
def page():
    return session.get(url).text
def normalize(text):
    return f'Page: {text}'
def lookup(key):
    return db.execute('SELECT ' + key)
def route(name):
    return lookup(key=name)"""
    direct, linked = inspect("return route(value)", setup=setup,
                             invoke="bot.invoke({'messages': [{'content': normalize(page())}]})")
    assert direct.rule_id == "AGT002" and direct.line == 8 and direct.suggested_fix is None
    assert [s.line for s in direct.trace] == [11, 12, 10, 8]
    assert linked.rule_id == "AGT006"
    assert [s.line for s in linked.trace] == [4, 14, 14, 14, 14, 13, 12, 10, 8]
    assert [s.label for s in linked.trace if s.kind == "helper"] == [
        "Return from page", "Return from normalize", "Call to route", "Call to lookup",
    ]


def test_helper_binding_isolated_across_calls():
    setup = "def load(query, arg):\n    return db.execute(query, (arg,))"
    assert inspect("load('SELECT ?', value)", setup=setup) == []
    finding, = inspect("load('SELECT ?', value)\nload(value, 'fixed')", setup=setup)
    assert [s.line for s in finding.trace] == [3, 5, 2]


def test_recursive_helper_terminates_and_marks_incomplete():
    warnings = []
    inspect("return recurse(value)", setup="def recurse(x):\n    return recurse(x)", diagnostics=warnings)
    assert any("helper analysis limit" in w for w in warnings)


@pytest.mark.parametrize("body", [
    "from httpx import Client as C\nc = C()\nc.get(value)",
    "import requests as r\nwith r.Session() as s:\n    s.request('POST', value)",
    "httpx.Client().post(url=value)",
    "session = requests.Session()\nfetch = session.get\nfetch(value)",
    "session = httpx.AsyncClient()\nreturn session.get(value)",
])
def test_clients_detect_destination(body):
    finding, = inspect(body)
    assert finding.rule_id == "AGT004"


def test_rebound_client_and_static_client_destination_are_quiet():
    assert inspect("web = httpx.Client()\nweb.get('https://host.invalid', params={'name': value})\n"
                   "web = {}\nreturn web.get(value)") == []


def test_ignored_helper_input_cannot_link_an_agent():
    direct, = inspect("return open(value)", setup="def local(x):\n    return 'ok'",
                      invoke="bot.invoke({'messages': [{'content':local(requests.get(url).text)}]})")
    assert direct.rule_id == "AGT003"


def test_clients_cross_helper_arguments_in_both_directions():
    setup = """import requests
def fetch(client, location):
    return client.get(location).text
session = requests.Session()"""
    direct, linked = inspect("return fetch(location=value, client=session)", setup=setup,
                             invoke="p = fetch(session, url)\nbot.invoke({'messages': [{'content': p}]})")
    assert direct.rule_id == "AGT004"
    assert linked.rule_id == "AGT006"
    assert [s.kind for s in linked.trace] == [
        "source", "helper", "message", "invoke", "registration", "helper", "operation",
    ]


def test_message_source_from_client_context_manager():
    setup = """def news():
    with httpx.Client() as api:
        return api.get(endpoint).text"""
    _, flow = inspect("open(value)", setup=setup,
                      invoke="bot.invoke({'messages': [{'content': news()}]})")
    assert flow.rule_id == "AGT006" and flow.trace[0].line == 3


def test_bound_encoder_cannot_be_swapped_on_one_branch():
    finding, = inspect("if flag:\n    escape = custom\n"
                       "requests.get(f'https://docs.invalid/?q={escape(value)}')",
                       setup="from urllib.parse import quote_plus as escape")
    assert finding.rule_id == "AGT004"
