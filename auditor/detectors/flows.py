import ast
from dataclasses import dataclass, replace

from ..finding import Finding, Step
from .operations import imports as python_imports
from .resolution import EMAIL_PARSER, GITHUB_REPOSITORY, MAX_DEPTH, RETRIEVER
from .resolution import alias_for, bind, client_arguments, qualified
from .tools import Capability


RETRIEVED_DOCUMENTS = "Retrieved document content"
EMAIL_CONTENT = "Parsed email content"
UPLOADED_CONTENT = "Uploaded file content"
EMAIL_INPUTS = {
    "email.message_from_bytes": "s",
    "email.message_from_string": "s",
    f"{EMAIL_PARSER}.parsebytes": "text",
    f"{EMAIL_PARSER}.parsestr": "text",
}
GITHUB_CONTENT = {
    f"{GITHUB_REPOSITORY}.get_issue": "GitHub issue content",
    f"{GITHUB_REPOSITORY}.get_pull": "GitHub pull request content",
}


@dataclass(frozen=True)
class Origin:
    line: int
    message: int | None = None
    via: tuple[tuple[str | None, int, str], ...] = ()
    file: str | None = None
    message_file: str | None = None
    label: str = "External page text"
    source_object: bool = False


class Sources:
    """Trace message input through expressions and bounded helper returns."""

    def __init__(self, scope, warn, budget=None):
        self.scope = scope
        self.warn = warn
        self.budget = budget if budget is not None else [64]

    def origins(self, expr, bindings=None, aliases=None, depth=0, imports=None) -> set[Origin]:
        bindings = self.scope.origins if bindings is None else bindings
        aliases = self.scope.aliases if aliases is None else aliases
        imports = self.scope.imports if imports is None else imports

        def trace(child):
            return self.origins(child, bindings, aliases, depth, imports)

        if isinstance(expr, ast.Name):
            return bindings.get(expr.id, set())
        if (isinstance(expr, ast.Await) and isinstance(expr.value, ast.Call)
                and qualified(expr.value.func, aliases) == f"{RETRIEVER}.ainvoke"):
            return {Origin(expr.value.lineno, file=self.scope.file, label=RETRIEVED_DOCUMENTS)}
        if isinstance(expr, ast.Call):
            callee = qualified(expr.func, aliases)
            if callee in {"requests.get", "httpx.get"}:
                return {Origin(expr.lineno, file=self.scope.file)}
            if callee == f"{RETRIEVER}.invoke":
                return {Origin(expr.lineno, file=self.scope.file, label=RETRIEVED_DOCUMENTS)}
            if callee in GITHUB_CONTENT:
                return {Origin(expr.lineno, file=self.scope.file, label=GITHUB_CONTENT[callee])}
            if callee == "streamlit.file_uploader":
                return {Origin(expr.lineno, file=self.scope.file, label=UPLOADED_CONTENT, source_object=True)}
            if callee in EMAIL_INPUTS:
                raw = expr.args[0] if expr.args else next(
                    (kw.value for kw in expr.keywords if kw.arg == EMAIL_INPUTS[callee]), None)
                if raw is not None and not isinstance(raw, (ast.Constant, ast.Starred)):
                    return {Origin(expr.lineno, file=self.scope.file, label=EMAIL_CONTENT, source_object=True)}
            if isinstance(expr.func, ast.Attribute):
                method = expr.func.attr
                if (method in {"get_body", "get_content", "get_payload"}
                        or (method == "get" and expr.args and is_subject(expr.args[0]))):
                    return {replace(origin, source_object=method == "get_body")
                            for origin in trace(expr.func.value)
                            if origin.label == EMAIL_CONTENT and origin.source_object}
                if method in {"read", "getvalue", "decode"}:
                    return {replace(origin, source_object=False) for origin in trace(expr.func.value)
                            if origin.label == UPLOADED_CONTENT and origin.source_object == (method != "decode")}
                if expr.func.attr == "format":
                    parts = [expr.func.value, *expr.args, *(kw.value for kw in expr.keywords)]
                    return set().union(*(trace(part) for part in parts))
                if expr.func.attr == "json":
                    return trace(expr.func.value)
                if (expr.func.attr == "join" and isinstance(expr.func.value, ast.Constant)
                        and isinstance(expr.func.value.value, str)
                        and len(expr.args) == 1 and not expr.keywords):
                    return trace(expr.args[0])
            helper = self.scope.helper(expr.func, self.scope.functions, imports, self.warn)
            if helper is not None and not (isinstance(expr.func, ast.Name) and expr.func.id in bindings):
                scope, fn = helper
                args = [trace(arg) for arg in expr.args]
                kwargs = {kw.arg: trace(kw.value) for kw in expr.keywords}
                bound = bind(fn, args, kwargs)
                if bound is None or any(isinstance(a, ast.Starred) for a in expr.args):
                    if scope is not self.scope:
                        self.warn(expr, "unresolved imported helper arguments", self.scope.file)
                    return set()
                if depth >= MAX_DEPTH or not self.budget[0]:
                    self.warn(expr, "message helper analysis limit reached", self.scope.file)
                    return set()
                self.budget[0] -= 1
                clients = client_arguments(fn, expr, aliases)
                child = Sources(scope, self.warn, self.budget)
                returned = child.helper(fn, bound, clients, depth + 1)
                step = (self.scope.file, expr.lineno, fn.name)
                return {replace(o, via=o.via + (step,)) for o in returned}
        if isinstance(expr, ast.Dict):
            result = set()
            for key, value in zip(expr.keys, expr.values):
                if isinstance(key, ast.Constant) and key.value in ("messages", "content"):
                    for origin in trace(value):
                        if key.value == "content":
                            origin = replace(origin, message=expr.lineno, message_file=self.scope.file)
                        result.add(origin)
            return result
        if isinstance(expr, ast.Attribute) and expr.attr in {"text", "content"}:
            return trace(expr.value)
        if isinstance(expr, ast.Attribute) and expr.attr in {"title", "body"}:
            return {origin for origin in trace(expr.value) if origin.label in GITHUB_CONTENT.values()}
        if isinstance(expr, ast.Attribute) and expr.attr == "page_content":
            return {origin for origin in trace(expr.value) if origin.label == RETRIEVED_DOCUMENTS}
        if isinstance(expr, (ast.GeneratorExp, ast.ListComp)) and len(expr.generators) == 1:
            generator = expr.generators[0]
            if isinstance(generator.target, ast.Name):
                name = generator.target.id
                local = {**bindings, name: trace(generator.iter)}
                local_aliases = {k: v for k, v in aliases.items() if k != name}
                local_imports = {k: v for k, v in imports.items() if k != name}
                return self.origins(expr.elt, local, local_aliases, depth, local_imports)
        if isinstance(expr, ast.Subscript):
            result = set()
            for origin in trace(expr.value):
                if origin.label == EMAIL_CONTENT and origin.source_object:
                    if is_subject(expr.slice):
                        result.add(replace(origin, source_object=False))
                else:
                    result.add(origin)
            return result
        if isinstance(expr, ast.Await):
            return trace(expr.value)
        if isinstance(expr, (ast.JoinedStr, ast.FormattedValue, ast.List, ast.Tuple, ast.BinOp)):
            return set().union(*(trace(child) for child in ast.iter_child_nodes(expr)))
        return set()

    def helper(self, fn, bound, clients, depth):
        aliases = self.scope.aliases.copy()
        imports = self.scope.imports.copy()
        for name in bound:
            aliases.pop(name, None)
            imports.pop(name, None)
        aliases.update(clients)
        return self.returned(fn.body, bound, aliases, depth, imports)

    def returned(self, body, bound, aliases, depth, imports):
        for stmt in body:
            if isinstance(stmt, ast.Return):
                return self.origins(stmt.value, bound, aliases, depth, imports)
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                aliases.update(python_imports(stmt))
                if self.scope.module is not None:
                    imports.update(self.scope.module.imports(stmt))
            elif isinstance(stmt, (ast.With, ast.AsyncWith)) and len(stmt.items) == 1:
                item = stmt.items[0]
                client = alias_for(item.context_expr, aliases)
                if not (client in {"requests", "httpx"} and isinstance(item.optional_vars, ast.Name)):
                    return set()
                aliases[item.optional_vars.id] = client
                if stmt.body and isinstance(stmt.body[-1], ast.Return):
                    return self.returned(stmt.body, bound, aliases, depth, imports)
                self.returned(stmt.body, bound, aliases, depth, imports)
            elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                if len(targets) != 1 or not isinstance(targets[0], ast.Name):
                    return set()
                name = targets[0].id
                bound[name] = self.origins(stmt.value, bound, aliases, depth, imports)
                alias = alias_for(stmt.value, aliases)
                aliases.pop(name, None)
                imports.pop(name, None)
                if alias:
                    aliases[name] = alias
            elif not isinstance(stmt, ast.Expr):
                return set()
        return set()


def is_subject(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.lower() == "subject"


def finding(file: str, origin: Origin, invocation: int, agent: str, cap: Capability) -> Finding:
    trace = (
        Step("source", origin.file or file, origin.line, origin.label),
        *(Step("helper", via_file or file, line, f"Return from {name}")
          for via_file, line, name in origin.via),
        Step("message", origin.message_file or file, origin.message or invocation, "Message content"),
        Step("invoke", file, invocation, f"Input to {agent}"),
        Step("registration", cap.registration_file or file, cap.registration, f"{agent} has {cap.tool}"),
        *(Step("helper", via_file or file, line, f"Call to {name}")
          for via_file, line, name in cap.via),
    )
    if cap.approval_line is not None:
        trace += (Step("approval", cap.file or file, cap.approval_line, "Recognized approval guard"),)
    trace += (Step("operation", cap.file or file, cap.operation, cap.risk.label),)
    note = ("A recognized approval guard restricts this action." if cap.guarded
            else f"Review the operation in {cap.risk.rule}.")
    return Finding(
        "AGT006", file, invocation, "External content reaches a tool-enabled agent",
        f"Available capability: {cap.risk.label}. {note}",
        "Remove unnecessary tools or enforce authorization outside the model.",
        severity="medium" if cap.guarded else cap.risk.severity, confidence="medium", trace=trace,
    )
