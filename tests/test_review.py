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
