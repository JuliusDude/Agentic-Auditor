"""Static name resolution shared by tool and message analysis."""

import ast


CLIENTS = {
    "requests.Session": "requests",
    "requests.session": "requests",
    "requests.sessions.Session": "requests",
    "httpx.Client": "httpx",
    "httpx.AsyncClient": "httpx",
}
RETRIEVER = "@vector-store-retriever"
RETRIEVER_CONSTRUCTORS = {
    "langchain_core.vectorstores.VectorStoreRetriever",
    "langchain_core.vectorstores.base.VectorStoreRetriever",
}
SEND_APIS = {"outbox.send", "smtp.sendmail", "smtp.send_message", "mailer.send"}
MAX_DEPTH = 4


def qualified(node: ast.AST, aliases: dict[str, str]) -> str:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return f"{qualified(node.value, aliases)}.{node.attr}"
    if isinstance(node, ast.Call):
        constructor = qualified(node.func, aliases)
        if constructor in RETRIEVER_CONSTRUCTORS:
            return RETRIEVER
        return CLIENTS.get(constructor, "")
    return ""


def alias_for(expr, aliases):
    """Do not infer a client merely from a variable called 'client' or 'session'."""
    name = qualified(expr, aliases)
    if name in {"requests", "httpx", RETRIEVER} or name in SEND_APIS:
        return name
    if isinstance(expr, (ast.Name, ast.Attribute)) and name.startswith(("requests.", "httpx.")):
        return name
    return None


def bind(fn, args, kwargs):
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
    # Only inline fully bound calls. Defaults may depend on enclosing state.
    if len(bound) != len(positional) + len(params.kwonlyargs):
        return None
    return bound


def client_arguments(fn, call, aliases):
    """Resolve recognized clients and retrievers passed to a helper."""
    bound = bind(fn, call.args, {kw.arg: kw.value for kw in call.keywords})
    return {param: name for param, expr in (bound or {}).items()
            if (name := alias_for(expr, aliases)) in {"httpx", "requests", RETRIEVER}}
