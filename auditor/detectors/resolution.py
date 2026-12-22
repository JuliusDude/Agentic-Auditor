"""Static name resolution shared by tool and message analysis."""

import ast


CLIENTS = {
    "aiohttp.ClientSession": "aiohttp",
    "requests.Session": "requests",
    "requests.session": "requests",
    "requests.sessions.Session": "requests",
    "httpx.Client": "httpx",
    "httpx.AsyncClient": "httpx",
}
RETRIEVER = "@vector-store-retriever"
GITHUB_CLIENT = "@github-client"
GITHUB_REPOSITORY = "@github-repository"
EMAIL_PARSER = "@email-parser"
TAVILY = "@tavily-client"
RETRIEVER_CONSTRUCTORS = {
    "langchain_core.vectorstores.VectorStoreRetriever",
    "langchain_core.vectorstores.base.VectorStoreRetriever",
}
OBJECT_FACTORIES = {
    **CLIENTS,
    "smtplib.SMTP": "smtp",
    "smtplib.SMTP_SSL": "smtp",
    "slack_sdk.WebClient": "@slack",
    "slack_sdk.web.async_client.AsyncWebClient": "@slack",
    "telegram.Bot": "@telegram",
    **dict.fromkeys(RETRIEVER_CONSTRUCTORS, RETRIEVER),
    "github.Github": GITHUB_CLIENT,
    "github.MainClass.Github": GITHUB_CLIENT,
    f"{GITHUB_CLIENT}.get_repo": GITHUB_REPOSITORY,
    "email.parser.BytesParser": EMAIL_PARSER,
    "email.parser.Parser": EMAIL_PARSER,
    "tavily.TavilyClient": TAVILY,
}
CLIENT_OBJECTS = set(OBJECT_FACTORIES.values())
SEND_APIS = {"@slack.chat_postMessage", "@telegram.send_message", "outbox.send", "smtp.sendmail", "smtp.send_message", "mailer.send"}
DELETE_APIS = {"os.remove", "os.unlink", "os.rmdir", "shutil.rmtree"}
REPLACE_API = "os.replace"
APPROVAL_APIS = SEND_APIS | DELETE_APIS | {REPLACE_API}
MAX_DEPTH = 4


def qualified(node: ast.AST, aliases: dict[str, str]) -> str:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return f"{qualified(node.value, aliases)}.{node.attr}"
    if isinstance(node, ast.Call):
        return OBJECT_FACTORIES.get(qualified(node.func, aliases), "")
    return ""


def alias_for(expr, aliases):
    """Do not infer a client merely from a variable called 'client' or 'session'."""
    name = qualified(expr, aliases)
    if name in CLIENT_OBJECTS or name in APPROVAL_APIS:
        return name
    if isinstance(expr, (ast.Name, ast.Attribute)) and name.startswith(("requests.", "httpx.")):
        return name
    return None


def bind(fn, args, kwargs, *, constant_defaults=None):
    """Map positional and named inputs to a simple local helper signature."""
    params = fn.args
    positional = params.posonlyargs + params.args
    if (params.vararg or params.kwarg or None in kwargs or len(args) > len(positional)
            or fn.decorator_list):
        return None
    bound = {p.arg: value for p, value in zip(positional, args)}
    named = {p.arg for p in params.args + params.kwonlyargs}
    if bound.keys() & kwargs.keys() or not kwargs.keys() <= named:
        return None
    bound.update(kwargs)
    if constant_defaults is not None:
        defaulted = zip(positional[len(positional) - len(params.defaults):], params.defaults)
        for param, expr in (*defaulted, *zip(params.kwonlyargs, params.kw_defaults)):
            if param.arg not in bound and isinstance(expr, ast.Constant):
                bound[param.arg] = constant_defaults(expr)
    # Inline fully resolved calls. Other defaults may depend on enclosing state.
    if len(bound) != len(positional) + len(params.kwonlyargs):
        return None
    return bound


def client_arguments(fn, call, aliases):
    """Resolve recognized clients and retrievers passed to a helper."""
    bound = bind(fn, call.args, {kw.arg: kw.value for kw in call.keywords}, constant_defaults=lambda expr: expr)
    return {param: name for param, expr in (bound or {}).items()
            if (name := alias_for(expr, aliases)) in CLIENT_OBJECTS}


def unpack(target, expr):
    """Pair simultaneous assignments before updating any bindings."""
    if isinstance(target, ast.Starred):
        yield from unpack(target.value, expr)
    elif isinstance(target, (ast.List, ast.Tuple)):
        items = target.elts
        values = [expr] * len(items)
        if isinstance(expr, (ast.List, ast.Tuple)) and not any(isinstance(v, ast.Starred) for v in expr.elts):
            star = next((i for i, t in enumerate(items) if isinstance(t, ast.Starred)), None)
            if star is not None and len(expr.elts) >= len(items) - 1:
                end = len(expr.elts) - len(items) + star + 1
                values = [*expr.elts[:star], ast.List(elts=expr.elts[star:end]), *expr.elts[end:]]
            elif len(items) == len(expr.elts):
                values = expr.elts
        for item, value in zip(items, values):
            yield from unpack(item, value)
    else:
        yield target, expr
