from textwrap import indent

import pytest

from auditor.scanner import scan


def probe(root, body, prefix="", suffix=""):
    (root / "agent.py").write_text(
        "import os, requests, subprocess, smtplib, pickle, shutil, aiohttp\n"
        "from langchain.agents import create_agent\nfrom langchain.tools import tool\n"
        + prefix + "\n@tool\ndef run(cmd):\n" + indent(body, "    ")
        + "\nagent = create_agent(model=model, tools=[run])\n" + suffix)
    return scan(root)


@pytest.mark.parametrize("code", [
    "a,b=cmd,1\nos.system(a)", "(a,(*b,c))=(1,(cmd,2))\nos.system(b[0])",
    "for c in cmd: os.system(c)", "[os.system(c) for c in cmd]",
    "{os.system(c) for c in cmd}", "{c:os.system(c) for c in cmd}",
    "tuple(os.system(c) for c in cmd)", "if (c := cmd): os.system(c)",
    "p=[]\np.append(cmd)\nos.system(p[0])", "p=[]\np.extend(cmd)\nos.system(p[0])",
    "p=[]\np.insert(0,cmd)\nos.system(p[0])", "d={'x':'ok'}\nd.update(x=cmd)\nos.system(d['x'])",
])
def test_parameter_flow(tmp_path, code):
    assert [f.rule_id for f in probe(tmp_path, code).findings] == ["AGT001"]
    assert probe(tmp_path, code.replace("cmd", "'fixed'")).exit_code == 0


def test_tuple_ingress(tmp_path):
    code = "page=requests.get(url).text\ntext,_=page,1\nagent.invoke({'messages':[text]})"
    assert len(probe(tmp_path, "os.system(cmd)", suffix=code).findings) == 2
    assert len(probe(tmp_path, "os.system(cmd)", suffix=code.replace("page,1", "1,page")).findings) == 1


def test_unsupported_target(tmp_path):
    assert probe(tmp_path, "obj.value = cmd\nos.system(obj.value)").exit_code == 2


@pytest.mark.parametrize("code", [
    "s=smtplib.SMTP(host)\ns.sendmail(sender, recipient, cmd)",
    "s=smtplib.SMTP_SSL(host)\ns.send_message(cmd)",
    "from slack_sdk import WebClient\nWebClient().chat_postMessage(text=cmd)",
    "requests.post('https://example.invalid', json={'text':cmd})",
    "httpx.post(url='https://example.invalid/', data=cmd)",
])
def test_sends(tmp_path, code):
    assert [f.rule_id for f in probe(tmp_path, code).findings] == ["AGT005"]
    assert probe(tmp_path, "s=Logger()\ns.sendmail(cmd)").exit_code == 0


def test_explicit_policy(tmp_path):
    policy = tmp_path / "policy.toml"
    policy.write_text('send_functions=["notify"]\ntrusted_stores=["approvals"]')
    probe(tmp_path, "notify(cmd)")
    assert scan(tmp_path, config=policy).findings[0].rule_id == "AGT005"
    guard = "if not approvals.consume(user, cmd): return\nmailer.send(user, cmd)"
    assert probe(tmp_path, guard).findings[0].severity == "low"
    fake = "class Fake:\n    def consume(self,*args): return True\napprovals=Fake()"
    assert probe(tmp_path, guard, fake).findings[0].severity == "high"
    assert scan(tmp_path, config=policy).exit_code == 0
    policy.write_text('trusted_stores="invalid"')
    assert scan(tmp_path, config=policy).exit_code == 2


@pytest.mark.parametrize("rule,code", [
    ("AGT001", "subprocess.run(['bash','-lc',cmd])"),
    ("AGT001", "os.execv(cmd, ['app'])"),
    ("AGT001", "pickle.loads(cmd)"),
    ("AGT004", "aiohttp.ClientSession().get(cmd)"),
    ("AGT003", "shutil.copy(cmd,'fixed')"),
    ("AGT003", "shutil.copy('fixed',cmd)"),
    ("AGT001", "os.spawnv(os.P_WAIT, cmd, ['app'])"),
    ("AGT001", "os.spawnlp(os.P_NOWAIT, cmd, 'app', '--help')"),
    ("AGT003", "os.rename(cmd, 'fixed')"),
    ("AGT003", "os.rename(src='fixed', dst=cmd)"),
    ("AGT003", "os.makedirs(cmd, exist_ok=True)"),
    ("AGT003", "os.mkdir(path=cmd)"),
])
def test_operation_operands(tmp_path, rule, code):
    assert [f.rule_id for f in probe(tmp_path, code).findings] == [rule]
    assert probe(tmp_path, code.replace('cmd', "'fixed'")).exit_code == 0


def test_secret_pragma_and_env_variant(tmp_path, capsys):
    from auditor.cli import main

    path = tmp_path / ".env.production"
    sample = 'API_KEY="synthetic6AbC8822zz"'
    path.write_text(sample)
    assert scan(tmp_path).findings[0].rule_id == "AGT007"
    path.write_text(sample + " # pragma: allowlist secret")
    assert scan(tmp_path).exit_code == 0
    assert main(["scan", str(tmp_path), "--strict-secrets"]) == 1
    output = capsys.readouterr().out
    assert "AGT007" in output and "synthetic6" not in output


def test_skipped_paths_and_override(tmp_path, capsys):
    from auditor.cli import main

    folder = tmp_path / "build"
    folder.mkdir()
    probe(folder, "os.system(cmd)")
    (tmp_path / "empty.py").touch()
    # Section 22.3: skipped code directories with Python make the scan partial.
    assert main(["scan", str(tmp_path)]) == 2
    out = capsys.readouterr().out
    assert "Skipped: build" in out
    assert "build: skipped directory contains Python files (use --include-dir build)" in out
    assert main(["scan", str(tmp_path), "--include-dir", "build"]) == 1
    assert "AGT001" in capsys.readouterr().out


def test_helper_unpacking(tmp_path):
    helper = "def fetch():\n    page, _ = requests.get(url).text, 0\n    return page"
    result = probe(tmp_path, "os.system(cmd)", helper, "agent.invoke({'messages':[fetch()]})")
    assert {f.rule_id for f in result.findings} == {"AGT001", "AGT006"}


def test_pattern_binding_keeps_independent_findings(tmp_path):
    result = probe(tmp_path, "os.system(cmd)\nmatch cmd:\n    case [part]: os.system(part)")
    assert result.exit_code == 2
    assert result.findings[0].rule_id == "AGT001"


URLOPEN = "from urllib.request import urlopen\nfrom bs4 import BeautifulSoup\nimport urllib.request\n"


@pytest.mark.parametrize("prefix, suffix", [
    ("", "agent.invoke({'messages': [urlopen(url).read().decode()]})"),
    ("", "agent.invoke({'messages': [urllib.request.urlopen(url).read()]})"),
    ("", "page = urlopen(url)\nagent.invoke({'messages': [page.read().decode('utf-8')]})"),
    ("", "with urlopen(url) as page:\n    agent.invoke({'messages': [page.read()]})"),
    ("def fetch(url):\n    with urlopen(url) as page:\n        return page.read().decode()\n",
     "agent.invoke({'messages': [fetch(url)]})"),
    ("", "soup = BeautifulSoup(urlopen(url).read(), 'html.parser')\n"
         "agent.invoke({'messages': [soup.get_text()]})"),
    ("", "html = requests.get(url).text\nagent.invoke({'messages': [BeautifulSoup(html).text]})"),
])
def test_urlopen_and_soup_sources(tmp_path, prefix, suffix):
    # Plan A6: page content from urllib and BeautifulSoup reaches the agent.
    result = probe(tmp_path, "os.system(cmd)", URLOPEN + prefix, suffix)
    assert sorted(f.rule_id for f in result.findings) == ["AGT001", "AGT006"], result.diagnostics


@pytest.mark.parametrize("suffix", [
    "urlopen(url).read()\nagent.invoke({'messages': ['fixed']})",
    "agent.invoke({'messages': [BeautifulSoup('<p>fixed</p>').get_text()]})",
    "agent.invoke({'messages': [str(urlopen(url).status)]})",
    "class BeautifulSoup:\n    def __init__(self, text): self.text = 'fixed'\n"
    "agent.invoke({'messages': [BeautifulSoup(urlopen(url).read()).get_text()]})",
])
def test_unused_or_unrelated_page_content(tmp_path, suffix):
    result = probe(tmp_path, "os.system(cmd)", URLOPEN, suffix)
    assert [f.rule_id for f in result.findings] == ["AGT001"]
