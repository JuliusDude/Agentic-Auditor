"""End-to-end regression checks across rule families, registrations and reports."""

from pathlib import Path

import pytest

from auditor.report import render
from auditor.scanner import scan


MULTI_TOOL = """\
from langchain.agents import create_agent as build
from httpx import get as fetch

def calculate(expression):
    return eval(expression)

def lookup(statement):
    return cursor.execute(statement)

def read(path):
    return open(path).read()

def download(url):
    return fetch(url)

def notify(message):
    outbox.send(recipient, message)

tools = [calculate, lookup, read, download, notify, notify]
bot = build(model, tools=tools)
page = fetch("https://example.invalid/").text
messages = []
messages.append({"role": "user", "content": "Ticket: {}".format(page)})
bot.invoke({"messages": messages})
"""


def test_seven_rules_have_distinct_stable_paths(tmp_path):
    (tmp_path / "suite.py").write_text(MULTI_TOOL)
    config = Path(__file__).parents[1] / "demo/victim_agent/mcp.json"
    (tmp_path / "mcp.json").write_bytes(config.read_bytes())
    result = scan(tmp_path)
    assert result.exit_code == 1
    assert not result.diagnostics
    direct = [f for f in result.findings if f.rule_id != "AGT006"]
    assert [(f.rule_id, f.file, f.line, f.severity) for f in direct] == [
        ("AGT007", "mcp.json", 5, "high"),
        ("AGT001", "suite.py", 5, "high"),
        ("AGT002", "suite.py", 8, "high"),
        ("AGT004", "suite.py", 14, "high"),
        ("AGT005", "suite.py", 17, "high"),
        ("AGT003", "suite.py", 11, "medium"),
    ]
    paths = [f for f in result.findings if f.rule_id == "AGT006"]
    assert len(paths) == 5
    for operation in direct[1:]:
        path, = [f for f in paths if f.trace[-1].line == operation.line]
        assert [step.line for step in path.trace] == [21, 23, 24, 20, operation.line]
        assert path.line == 24 and path.severity == operation.severity
        assert operation.rule_id in path.explanation
        assert path.trace[-1].label in operation.evidence
    assert render(result) == render(scan(tmp_path))
    assert render(result) in render(result, markdown=True)
    assert all(f.suggested_fix is None and f.verified is None for f in result.findings)


@pytest.mark.parametrize("replacement", [
    "other = build(model, tools=[])\nother.invoke({'messages': messages})",
    "messages = []\nbot.invoke({'messages': messages})",
    "bot.invoke({'messages': [{'content': 'fixed'}]})",
])
def test_no_cross_agent_or_stale_message_paths(tmp_path, replacement):
    source = MULTI_TOOL.replace('bot.invoke({"messages": messages})', replacement)
    (tmp_path / "case.py").write_text(source)
    result = scan(tmp_path)
    assert not result.diagnostics
    assert sorted(f.rule_id for f in result.findings) == [
        "AGT001", "AGT002", "AGT003", "AGT004", "AGT005",
    ]


def test_constant_resource_maps_and_unpacked_arguments(tmp_path):
    source = """\
FILES = {"summary": "summary.txt"}
URLS = {"docs": "https://docs.invalid/"}
def action(key):
    open(FILES[key])
    requests.get(URLS[key])
agent = create_agent(model, tools=[action])
"""
    target = tmp_path / "resources.py"
    target.write_text(source)
    assert scan(tmp_path).exit_code == 0
    target.write_text(source.replace("requests.get(URLS[key])", "requests.get(**options)"))
    result = scan(tmp_path)
    assert result.exit_code == 2
    assert result.diagnostics == ["resources.py:5: unresolved argument unpacking for AGT004"]


@pytest.mark.parametrize("name", [".env", "config.py"])
def test_credential_references_and_synthetic_values(tmp_path, name):
    target = tmp_path / name
    target.write_text('API_KEY = os.environ["API_KEY"]' if name.endswith(".py") else "API_KEY=${API_KEY}")
    assert scan(tmp_path).exit_code == 0
    synthetic = "zQ7xFg9aX4Hk2nT8sYp3"
    target.write_text(f'# fixture\nAPI_KEY="{synthetic}"\n')
    result = scan(tmp_path)
    finding, = result.findings
    assert (finding.rule_id, finding.file, finding.line) == ("AGT007", name, 2)
    assert synthetic not in repr(result)
    assert synthetic not in render(result, markdown=True, show_fixes=True)


@pytest.mark.parametrize("value, expected", [
    ('api_key = "your_api_key"  # tutorial', 0),
    ("api_key = 'YOUR_API_KEY'", 0),
    ('api_key = "your_api_key_aB3z9Y2qK8sN"', 1),
    ('api_key = "your_api_key"; password = "aB3z9Y2qK8sN"', 1),
])
def test_exact_tutorial_placeholders_only(tmp_path, value, expected):
    (tmp_path / "demo.py").write_text(value)
    result = scan(tmp_path)
    assert result.exit_code == expected
    assert len(result.findings) == expected


@pytest.mark.parametrize("name, text, line", [
    ("config.yaml", "database:\n  password: Zq7vR2mXp9LkT4wB\n", 2),
    ("deploy/values.YML", "auth:\n  api_key: 'zQ7xFg9aX4Hk2nT8sYp3'\n", 2),
    (".envrc", 'export OPENAI_API_KEY="zQ7xFg9aX4Hk2nT8sYp3"\n', 1),
    ("compose.yml", "environment:\n  POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}\n", None),
    ("ci.yaml", "env:\n  API_KEY: ${{ secrets.API_KEY }}\n", None),
])
def test_yaml_and_envrc_credentials(tmp_path, name, text, line):
    # Plan A8: YAML and direnv files are checked for credentials only.
    target = tmp_path / name
    target.parent.mkdir(exist_ok=True)
    target.write_text(text)
    result = scan(tmp_path)
    assert not result.skipped and not result.diagnostics
    assert [(f.rule_id, f.file.replace("\\", "/"), f.line) for f in result.findings] == (
        [("AGT007", name, line)] if line else [])
    assert "zQ7xFg9aX4Hk2nT8sYp3" not in render(result, markdown=True, show_fixes=True)


def test_yaml_backup_names_stay_skipped(tmp_path):
    (tmp_path / "config.yaml.bak").write_text("password: Zq7vR2mXp9LkT4wB\n")
    (tmp_path / "empty.py").touch()
    assert (scan(tmp_path).exit_code, scan(tmp_path).skipped) == (0, ["config.yaml.bak"])


@pytest.mark.parametrize("name, line", [
    ("settings.py", "# aws_secret_access_key = 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY'"),
    ("settings.py", 'github_token = "a94a8fe5ccb19ba61c4c0873d391e987982fbbd3"'),
    ("settings.py", 'cfg = {"logo": "data:image/png;base64,AAAA", "password": "Xk9#mPq2$vLw8!"}'),
    (".env", "DATABASE_URL=postgres://admin:Zq7vR2mXp9LkT4wB@localhost:5432/prod"),
])
@pytest.mark.parametrize("strict", [False, True])
def test_line_context_does_not_hide_credentials(tmp_path, name, line, strict):
    # Comments, hex digests, embedded images and local hosts can share a line
    # with a real credential. Plan A1 keeps whole-line filters out.
    (tmp_path / name).write_text(line + "\n")
    finding, = scan(tmp_path, strict_secrets=strict).findings
    assert (finding.rule_id, finding.line) == ("AGT007", 1)


ENV_VALUE = "zQ7xFg9aX4Hk2nT8sYp3"


@pytest.mark.parametrize("name", [".env", ".env.production", ".envrc"])
@pytest.mark.parametrize("line", [
    f"OPENAI_API_KEY={ENV_VALUE}",
    f"export GITHUB_TOKEN={ENV_VALUE}",
    f"  DB_PASSWORD = {ENV_VALUE}  # local only",
    f"AWS_SECRET_ACCESS_KEY={ENV_VALUE}",
    f"client_secret={ENV_VALUE}",
    f"STRIPE_SECRET={ENV_VALUE}",
])
def test_unquoted_env_credentials(tmp_path, name, line):
    # Plan A9: detect-secrets reports only quoted values in these files.
    (tmp_path / name).write_text(f"# settings\nDEBUG=true\n{line}\n")
    result = scan(tmp_path)
    finding, = result.findings
    assert (finding.rule_id, finding.file, finding.line) == ("AGT007", name, 3)
    assert ENV_VALUE not in repr(result)
    assert ENV_VALUE not in render(result, markdown=True, show_fixes=True)


@pytest.mark.parametrize("line", [
    "OPENAI_API_KEY=",
    "OPENAI_API_KEY=${OPENAI_API_KEY}",
    "OPENAI_API_KEY=$OPENAI_API_KEY",
    "export OPENAI_API_KEY=$(op read op://vault/openai)",
    "OPENAI_API_KEY=your_api_key_here",
    "OPENAI_API_KEY=changeme",
    "OPENAI_API_KEY=<your-key>",
    "OPENAI_API_KEY=xxxxxxxxxxxxxxxx",
    "DB_PASSWORD=short",
    "PASSWORD_MIN_LENGTH=12345678",
    "TOKEN_URL=https://auth.example.invalid/token",
    "SORT_KEY=created_at_descending",
    "MAX_TOKENS=4096",
    f"# OPENAI_API_KEY={ENV_VALUE}x",
    f"OPENAI_API_KEY={ENV_VALUE}  # pragma: allowlist secret",
    f"# pragma: allowlist nextline secret\nOPENAI_API_KEY={ENV_VALUE}",
])
def test_unquoted_env_non_credentials(tmp_path, line):
    (tmp_path / ".env").write_text(line + "\n")
    result = scan(tmp_path)
    if line.startswith("# OPENAI"):
        # A commented value stays visible to the existing line plugins only.
        assert all(f.line == 1 for f in result.findings)
        return
    assert not result.findings, line


def test_unquoted_env_strict_ignores_pragma(tmp_path):
    (tmp_path / ".env").write_text(f"OPENAI_API_KEY={ENV_VALUE}  # pragma: allowlist secret\n")
    assert scan(tmp_path).exit_code == 0
    assert [f.line for f in scan(tmp_path, strict_secrets=True).findings] == [1]


def test_env_quoted_and_unquoted_share_one_finding(tmp_path):
    (tmp_path / ".env").write_text(f'API_KEY="{ENV_VALUE}"\n')
    assert [f.line for f in scan(tmp_path).findings] == [1]


def test_unquoted_assignments_outside_env_files(tmp_path):
    # Shell-style parsing applies only to dotenv and direnv files. In Python
    # an unquoted right-hand side is a name, not a value.
    (tmp_path / "settings.py").write_text("OPENAI_API_KEY=loaded_from_vault_client\n")
    assert scan(tmp_path).exit_code == 0
