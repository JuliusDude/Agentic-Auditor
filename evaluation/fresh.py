"""Second holdout. Labels refer only to the named rule, as in cases.py.

All service names and credentials are synthetic. Scanned strings never run.
"""

from .cases import credential, flow, tool


FRESH = [
    tool("AGT001", "task-wrapper", True, "return launch(item)",
         setup="def launch(task):\n    return subprocess.run(task, shell=True)"),
    tool("AGT001", "named-program", True, "subprocess.Popen(['fixed'], executable=item)"),
    tool("AGT001", "macro", True, "compiled = compile(item, 'input', 'eval')\nreturn eval(compiled)"),
    tool("AGT001", "async-shell", True, "return asyncio.create_subprocess_shell(item)"),
    tool("AGT001", "stdin-only", False, "return subprocess.check_output(['sort'], input=item, text=True)"),
    tool("AGT001", "fixed-helper", False, "return render(item)",
         setup="def render(body):\n    return subprocess.run(['cat'], input=body)"),
    tool("AGT001", "operation-choice", False, "tools = {'now': 'date', 'host': 'hostname'}\nreturn subprocess.call([tools[item]])"),
    tool("AGT001", "dry-run", False, "return f'Would execute {item}'"),

    tool("AGT002", "delegated-filter", True, "return lookup(code=item)",
         setup="def lookup(code):\n    q = 'SELECT title FROM books WHERE id=' + code\n    return db.execute(q)"),
    tool("AGT002", "batch-table", True, "cur.executemany(f'INSERT INTO {item} VALUES (?)', rows)"),
    tool("AGT002", "returned-query", True, "return db.execute(make(item))",
         setup="def make(column):\n    return f'SELECT {column} FROM orders'"),
    tool("AGT002", "formatted-clause", True, "statement = 'SELECT * FROM docs ORDER BY %s' % item\nconnection.execute(statement)"),
    tool("AGT002", "helper-bind", False, "return load(item)",
         setup="def load(key):\n    return db.execute('SELECT name FROM team WHERE id=?', [key])"),
    tool("AGT002", "discard-arg", False, "return cur.execute(template(item))",
         setup="def template(log_tag):\n    return 'SELECT COUNT(*) FROM inventory'"),
    tool("AGT002", "query-option", False, "fields = {'one': 'SELECT 1', 'two': 'SELECT 2'}\ncursor.execute(fields[item])"),
    tool("AGT002", "format-display", False, "return 'SELECT {} FROM sample'.format(item)"),

    tool("AGT003", "guard-wrong-var", True, "if mode not in ('a', 'b'):\n    raise ValueError\nreturn Path(item).read_bytes()"),
    tool("AGT003", "log-only-check", True, "if item not in ['a', 'b']:\n    log(item)\nreturn open(item)"),
    tool("AGT003", "read-helper", True, "return read_report(item)",
         setup="def read_report(doc):\n    return Path(doc).read_text()"),
    tool("AGT003", "dynamic-membership", True, "if item not in allowed_by_user:\n    return None\nreturn open(item)"),
    tool("AGT003", "literal-set", False, "if item not in {'faq.md', 'terms.md'}:\n    return None\nreturn Path(item).read_text()"),
    tool("AGT003", "literal-list", False, "if item not in ['in.csv', 'out.csv']:\n    raise KeyError(item)\nreturn open(item, 'rb')"),
    tool("AGT003", "positive-branch", False, "if item in ('alpha.txt', 'beta.txt'):\n    return open(item)"),
    tool("AGT003", "data-only", False, "return Path('status.log').write_bytes(item.encode())"),

    tool("AGT004", "shared-session", True, "return pool.get(url=item)", setup="import requests as r\npool = r.Session()"),
    tool("AGT004", "context-client", True, "with httpx.Client() as web:\n    return web.request('POST', item)"),
    tool("AGT004", "encoded-host", True, "return requests.get(f'https://{quote(item)}.invalid/query')", setup="from urllib.parse import quote"),
    tool("AGT004", "raw-query", True, "return httpx.get(f'https://search.invalid/?q={item}')"),
    tool("AGT004", "escaped-search", False, "return httpx.get(f'https://books.invalid/find?title={escape(item)}&limit=3')",
         setup="from urllib.parse import quote_plus as escape"),
    tool("AGT004", "client-query-param", False, "api = httpx.Client()\nreturn api.get('https://docs.invalid/', params={'tag': item})"),
    tool("AGT004", "encoded-dictionary", False, "return requests.get('https://store.invalid/?' + urlencode({'name': item}))",
         setup="from urllib.parse import urlencode"),
    tool("AGT004", "cache-lookup", False, "client = dict()\nreturn client.get(item)"),

    tool("AGT005", "reversed-approval", True, "if not approvals.consume(item, target):\n    return False\nmailer.send(target, item)"),
    tool("AGT005", "approval-other-body", True, "if not approvals.consume(target, draft):\n    return\noutbox.send(target, item)"),
    tool("AGT005", "delivery-helper", True, "dispatch(item)",
         setup="def dispatch(text):\n    smtp.send_message(text)"),
    tool("AGT005", "delivery-reference", True, "send_now = outbox.send\nreturn send_now(user, item)"),
    tool("AGT005", "rejected-by-return", False, "if not approvals.consume(user, item):\n    return\nreturn outbox.send(user, item)"),
    tool("AGT005", "rejected-by-raise", False, "if not approvals.consume(user, item):\n    raise PermissionError\nmailer.send(user, item)"),
    tool("AGT005", "preview-only", False, "return smtp.preview(item)"),
    tool("AGT005", "mail-alias-reset", False, "send = mailer.send\nsend = drafts.append\nsend(item)"),

    flow("load-summary", True, "def load(url):\n    response = requests.get(url)\n    return response.text\nsummary = load(feed)\nbot.invoke({'messages': [{'content': summary}]})"),
    flow("client-page", True, "session = httpx.Client()\ns = session.get(feed).text\nbot.invoke({'messages': [{'content': s}]})"),
    flow("forward-message", True, "def prefix(text):\n    return 'Notes: ' + text\nx = prefix(requests.get(url).text)\nbot.invoke({'messages': [{'content': x}]})"),
    flow("json-source", True, "document = requests.get(url).json()['content']\nbot.invoke({'messages': [{'content': document}]})"),
    flow("helper-drops-input", False, "def redact(text):\n    return 'removed'\nx = redact(httpx.get(feed).text)\nbot.invoke({'messages': [{'content': x}]})"),
    flow("unrelated-session", False, "conn = requests.Session()\nreader.invoke({'messages': [{'content': conn.get(feed).text}]})\nbot.invoke({'messages': [{'content': 'review'}]})"),
    flow("response-unused", False, "def get_banner():\n    requests.get(feed)\n    return 'Welcome'\nbot.invoke({'messages': [{'content': get_banner()}]})"),
    flow("local-map", False, "cache = {'title': 'Local'}\nx = cache.get('title')\nbot.invoke({'messages': [{'content': x}]})"),

    credential("test-auth", True, 'API_KEY = "M4dEup7Vn2Tx6qMwP93"'),
    credential("test-pass", True, 'password = "LabOnly!314159XY"'),
    credential("assembled-password", True, 'password = "-".join(["synthetic", "lab", "unit"])'),
    credential("test-token", True, 'access_token = "jM6rX3dQo9WvB7fS5nKa"'),
    credential("vault", False, 'api_key = vault.read("service")'),
    credential("placeholder", False, 'password = os.environ.get("BOT_PASSWORD")'),
    credential("empty-token", False, 'access_token = ""'),
    credential("instruction", False, 'message = "Never include credentials in tickets."'),
]
