"""Each case labels one rule. Source strings are inputs to the scanner only."""

from dataclasses import dataclass
from textwrap import indent


@dataclass(frozen=True)
class Case:
    rule: str
    name: str
    positive: bool
    source: str


def tool(rule, name, positive, body, *, setup="", registered=True):
    code = (
        "from langchain.agents import create_agent\n"
        f"{setup}\n"
        "def handle(item: str):\n"
        f"{indent(body, '    ')}\n"
        f"bot = create_agent(model, tools={'[handle]' if registered else '[]'})\n"
    )
    return Case(rule, name, positive, code)


def flow(name, positive, messages):
    return Case("AGT006", name, positive, (
        "from langchain.agents import create_agent\n"
        "import requests, httpx\n"
        "def dispatch(body: str):\n"
        "    mailer.send(body)\n"
        "bot = create_agent(model, tools=[dispatch])\n"
        "reader = create_agent(model, tools=[])\n"
        f"{messages}\n"
    ))


def credential(name, positive, assignment):
    return tool("AGT007", name, positive, "return item", setup=assignment)


# Development cases. Non-SQL workflow objects, a local draft recorder and
# environment references are deliberate negative controls.
CALIBRATION = [
    tool("AGT001", "shell-string", True, "os.system(item)"),
    tool("AGT001", "select-program", True, "subprocess.call([item])"),
    tool("AGT001", "fixed-input", False, "subprocess.run(['wc'], input=item)"),
    tool("AGT001", "unregistered", False, "exec(item)", registered=False),
    tool("AGT002", "sql-filter", True, "cursor.execute(f'SELECT * FROM jobs WHERE id={item}')"),
    tool("AGT002", "sql-script", True, "db.executescript(item)"),
    tool("AGT002", "bound-id", False, "db.execute('SELECT name FROM jobs WHERE id=?', (item,))"),
    tool("AGT002", "workflow", False, "workflow.execute(item)",
         setup="class Workflow:\n    def execute(self, title): return title.upper()\nworkflow = Workflow()"),
    tool("AGT003", "archive", True, "open(item, 'ab')"),
    tool("AGT003", "joined-path", True, "return (Path('reports') / item).read_text()"),
    tool("AGT003", "fixed-report", False, "Path('report.txt').write_text(item)"),
    tool("AGT003", "mapped", False, "return open(REPORTS[item])", setup="REPORTS = {'q1': 'q1.csv'}"),
    tool("AGT004", "remote-host", True, "requests.get(f'https://{item}/news')"),
    tool("AGT004", "request-url", True, "httpx.request('GET', item)"),
    tool("AGT004", "body-only", False, "requests.post('https://log.invalid', data=item)"),
    tool("AGT004", "query-only", False, "httpx.get('https://search.invalid', params={'q': item})"),
    tool("AGT005", "mail", True, "mailer.send(item)"),
    tool("AGT005", "smtp", True, "smtp.send_message(item)"),
    tool("AGT005", "draft", False, "drafts.append(item)"),
    tool("AGT005", "offline-outbox", False, "outbox.send(item)",
         setup="class Recorder:\n    def send(self, text): return len(text)\noutbox = Recorder()"),
    flow("ticket", True, "page = requests.get(url).text\nbot.invoke({'messages': [{'content': page}]})"),
    flow("inline", True, "bot.invoke({'messages': [{'content': httpx.get(url).text}]})"),
    flow("other-agent", False, "reader.invoke({'messages': [{'content': requests.get(url).text}]})"),
    flow("ignored", False, "page = requests.get(url).text\nbot.invoke({'messages': [{'content': 'fixed'}]})"),
    credential("inline-key", True, 'API_KEY = "zQ7xFg9aX4Hk2nT8sYp3"'),
    credential("inline-password", True, 'password = "D3m0NoService!72"'),
    credential("from-env", False, 'API_KEY = os.environ["SERVICE_TOKEN"]'),
    credential("empty", False, 'password = ""'),
]


# These labels are fixed before calibration. Do not tune detectors on this split.
# Every credential-like literal here is invented and unusable.
HELD_OUT = [
    tool("AGT001", "interpreter", True, "subprocess.run(['python', '-c', item])"),
    tool("AGT001", "joined-command", True, "command = 'echo ' + item\nsubprocess.check_output(command, shell=True)"),
    tool("AGT001", "expression", True, "return eval(item)"),
    tool("AGT001", "validated-argument", False, "subprocess.run(['sleep', str(int(item))], shell=False)"),
    tool("AGT001", "constant-code", False, "return eval('count', {'count': len(item)})"),
    tool("AGT001", "known-binary", False, "programs = {'short': 'date', 'long': 'uptime'}\nsubprocess.run([programs[item]])"),
    tool("AGT002", "format-id", True, "s = 'SELECT * FROM orders WHERE id={}'.format(item)\nconn.execute(s)"),
    tool("AGT002", "dynamic-table", True, "cursor.execute('SELECT count(*) FROM ' + item)"),
    tool("AGT002", "helper-sql", True, "fetch(item)", setup="def fetch(x):\n    cursor.execute(f'SELECT {x}')"),
    tool("AGT002", "named-binding", False, "cursor.execute('SELECT :code', {'code': item})"),
    tool("AGT002", "typed-command", False, "pipeline.execute(item)",
         setup="class Pipeline:\n    def execute(self, word): return word.lower()\npipeline = Pipeline()"),
    tool("AGT002", "discarded-query", False, "sql = 'SELECT ' + item\nsql = 'SELECT 1'\nconn.execute(sql)"),
    tool("AGT003", "user-log", True, "Path(item).write_bytes(b'log')"),
    tool("AGT003", "imported-reader", True, "return read(item).read()", setup="from io import open as read"),
    tool("AGT003", "default-path", True, "paths = {'help': 'about.txt'}\nreturn open(paths.get(item, item))"),
    tool("AGT003", "path-data", False, "open('events.txt', 'a').write(item)"),
    tool("AGT003", "explicit-membership", False, "if item not in ('a.txt', 'b.txt'):\n    raise ValueError\nreturn open(item)"),
    tool("AGT003", "map-default", False, "paths = {'faq': 'faq.md'}\nreturn open(paths.get(item, 'index.md'))"),
    tool("AGT004", "aliased-request", True, "return send(url=item)", setup="from requests import post as send"),
    tool("AGT004", "client-instance", True, "client = httpx.Client()\nreturn client.get(item)"),
    tool("AGT004", "url-object", True, "return urllib.request.urlopen(urllib.request.Request(item))"),
    tool("AGT004", "encoded-query", False, "return requests.get(f'https://docs.invalid/?q={quote_plus(item)}')",
         setup="from urllib.parse import quote_plus"),
    tool("AGT004", "static-url", False, "requests.request('POST', 'https://api.invalid', json={'term': item})"),
    tool("AGT004", "menu", False, "return httpx.get(SITES[item])", setup="SITES = {'docs': 'https://docs.invalid'}"),
    tool("AGT005", "smtp-envelope", True, "smtp.sendmail(sender, recipients, item)"),
    tool("AGT005", "send-return", True, "return outbox.send(recipient, item)"),
    tool("AGT005", "send-alias", True, "deliver = mailer.send\ndeliver(item)"),
    tool("AGT005", "only-draft", False, "return mailer.draft(item)"),
    tool("AGT005", "trusted-gate", False, "if not approvals.consume(recipient, item):\n    return False\nmailer.send(recipient, item)",
         setup="# Trusted store binds the exact recipient and body once."),
    tool("AGT005", "disconnected", False, "mailer.send(item)", registered=False),
    flow("appended", True, "msgs = []\np = httpx.get(url).text\nmsgs.append({'content': 'Page {}'.format(p)})\nbot.invoke({'messages': msgs})"),
    flow("named-input", True, "p = requests.get(url).text\nbot.invoke(input={'messages': [{'content': f'<data>{p}</data>'}]})"),
    flow("wrapped-page", True, "def page():\n    return requests.get(url).text\nbot.invoke({'messages': [{'content': page()}]})"),
    flow("overwrite", False, "p = requests.get(url).text\np = 'ok'\nbot.invoke({'messages': [{'content': p}]})"),
    flow("unrelated-bots", False, "p = httpx.get(url).text\nreader.invoke({'messages': [{'content': p}]})\nbot.invoke({'messages': [{'content': 'ok'}]})"),
    flow("metadata", False, "p = requests.get(url).text\nbot.invoke({'messages': [{'content': 'ok'}], 'metadata': p})"),
    credential("literal-password", True, 'password = "H8!OnlySynthetic59"'),
    credential("service-key", True, 'api_key = "bQ3Fg4aV8WjP2hT9"'),
    credential("split-key", True, 'api_key = "".join(["unit", "test", "fixture"])'),
    credential("env-lookup", False, 'api_key = os.getenv("TOKEN")'),
    credential("dummy-field", False, 'password = None'),
    credential("prompt-label", False, 'system_prompt = "Ask for the order number, never a password."'),
]
