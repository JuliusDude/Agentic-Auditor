"""Small, explicit rewrites. No target code is imported or evaluated."""

import ast
import re
from urllib.parse import urlsplit


def _sql(call, assignment, name, parameter):
    # Only SQLite's positional binding syntax is known here. Limit the grammar
    # to a single, fully quoted string value in a simple equality comparison.
    connection = assignment.value
    if not (isinstance(connection, ast.Call) and ast.unparse(connection.func) == "sqlite3.connect"
            and ast.unparse(call.func) == f"{name}.execute" and not call.keywords):
        return None
    query = call.args[0]
    if not isinstance(query, ast.JoinedStr) or len(query.values) != 3:
        return None
    prefix, value, suffix = query.values
    if not (isinstance(prefix, ast.Constant) and isinstance(suffix, ast.Constant)
            and suffix.value == "'" and isinstance(value, ast.FormattedValue)
            and value.conversion == -1 and value.format_spec is None
            and isinstance(value.value, ast.Name) and value.value.id == parameter):
        return None
    if not re.fullmatch(r"SELECT +(?:\*|\w+) +FROM +\w+ +WHERE +\w+ *= *'",
                        prefix.value, flags=re.I | re.ASCII):
        return None
    sql = prefix.value[:-1] + "?"
    return f"{name}.execute({sql!r}, ({parameter},))"


def _destination(url):
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?:/[A-Za-z0-9._/-]*)?", url):
        return False
    return bool(urlsplit(url).hostname)


def _mapped(rule, call, assignment, name, parameter):
    # Require a fresh dictionary and an explicit raw-input fallback. No new
    # destinations or commands are inferred from example names or comments.
    mapping = assignment.value
    if not (isinstance(mapping, ast.Dict) and mapping.keys
            and all(isinstance(x, ast.Constant) and isinstance(x.value, str) and x.value
                    for x in [*mapping.keys, *mapping.values])):
        return None
    fallback = call.args[0]
    if not (isinstance(fallback, ast.Call) and ast.unparse(fallback.func) == f"{name}.get"
            and not fallback.keywords and len(fallback.args) == 2
            and all(isinstance(arg, ast.Name) and arg.id == parameter for arg in fallback.args)):
        return None
    values = [v.value for v in mapping.values]
    lookup = f"{name}[{parameter}]"
    api = ast.unparse(call.func)
    if rule == "AGT001" and api == "subprocess.run":
        if not all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", v) for v in values):
            return None
        if not (len(call.keywords) == 1 and call.keywords[0].arg == "shell"
                and isinstance(call.keywords[0].value, ast.Constant)
                and call.keywords[0].value.value is True):
            return None
        return f"subprocess.run([{lookup}], shell=False)"
    if call.keywords:
        return None
    if rule == "AGT003" and api == "open":
        return f"open({lookup})"
    if rule == "AGT004" and api in {"requests.get", "httpx.get"} and all(map(_destination, values)):
        redirects = "allow_redirects" if api == "requests.get" else "follow_redirects"
        return f"{api}({lookup}, {redirects}=False)"
    return None


def replacement(fn, rule, line, aliases):
    """Return a replacement for a complete single-line statement, or abstain."""
    body = fn.body[int(ast.get_docstring(fn) is not None):]
    args = fn.args
    if (len(body) != 2 or len(args.args) != 1 or args.posonlyargs or args.kwonlyargs
            or args.vararg or args.kwarg):
        return None
    parameter = args.args[0].arg
    assignment, statement = body
    if not (isinstance(assignment, ast.Assign) and len(assignment.targets) == 1
            and isinstance(assignment.targets[0], ast.Name)
            and isinstance(statement, (ast.Return, ast.Expr))
            and statement.lineno == statement.end_lineno == line):
        return None
    name = assignment.targets[0].id
    if parameter == name:
        return None
    call = statement.value
    if not isinstance(call, ast.Call) or len(call.args) != 1:
        return None
    module = "sqlite3" if rule == "AGT002" else ast.unparse(call.func).split(".")[0]
    if module in {name, parameter} or (module != "open" and aliases.get(module) != module):
        return None
    if rule == "AGT002":
        if not isinstance(args.args[0].annotation, ast.Name) or args.args[0].annotation.id != "str":
            return None
        changed = _sql(call, assignment, name, parameter)
    else:
        changed = _mapped(rule, call, assignment, name, parameter)
    if changed:
        return ("return " if isinstance(statement, ast.Return) else "") + changed
    return None
