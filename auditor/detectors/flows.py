import ast
from dataclasses import dataclass, replace

from ..finding import Finding, Step
from .operations import imports
from .resolution import MAX_DEPTH, alias_for, bind, client_arguments, qualified
from .tools import Capability


@dataclass(frozen=True)
class Origin:
    line: int
    message: int | None = None
    via: tuple[tuple[int, str], ...] = ()


class Sources:
    """Trace message input through expressions and bounded, same-file helper returns."""

    def __init__(self, scope, warn):
        self.scope = scope
        self.warn = warn
        self.remaining = 64

    def origins(self, expr, bindings=None, aliases=None, depth=0) -> set[Origin]:
        bindings = self.scope.origins if bindings is None else bindings
        aliases = self.scope.aliases if aliases is None else aliases

        def trace(child):
            return self.origins(child, bindings, aliases, depth)

        if isinstance(expr, ast.Name):
            return bindings.get(expr.id, set())
        if isinstance(expr, ast.Call):
            if qualified(expr.func, aliases) in {"requests.get", "httpx.get"}:
                return {Origin(expr.lineno)}
            if isinstance(expr.func, ast.Attribute):
                if expr.func.attr == "format":
                    parts = [expr.func.value, *expr.args, *(kw.value for kw in expr.keywords)]
                    return set().union(*(trace(part) for part in parts))
                if expr.func.attr == "json":
                    return trace(expr.func.value)
            if (isinstance(expr.func, ast.Name) and expr.func.id not in bindings
                    and expr.func.id in self.scope.functions):
                fn, _ = self.scope.functions[expr.func.id]
                args = [trace(arg) for arg in expr.args]
                kwargs = {kw.arg: trace(kw.value) for kw in expr.keywords}
                bound = bind(fn, args, kwargs)
                if bound is None or any(isinstance(a, ast.Starred) for a in expr.args):
                    return set()
                if depth >= MAX_DEPTH or not self.remaining:
                    self.warn(expr, "message helper analysis limit reached")
                    return set()
                self.remaining -= 1
                clients = client_arguments(fn, expr, aliases)
                returned = self.helper(fn, bound, clients, depth + 1)
                return {replace(o, via=o.via + ((expr.lineno, fn.name),)) for o in returned}
        if isinstance(expr, ast.Dict):
            result = set()
            for key, value in zip(expr.keys, expr.values):
                if isinstance(key, ast.Constant) and key.value in ("messages", "content"):
                    for origin in trace(value):
                        result.add(replace(origin, message=expr.lineno) if key.value == "content" else origin)
            return result
        if isinstance(expr, ast.Attribute) and expr.attr in {"text", "content"}:
            return trace(expr.value)
        if isinstance(expr, (ast.Subscript, ast.Await)):
            return trace(expr.value)
        if isinstance(expr, (ast.JoinedStr, ast.FormattedValue, ast.List, ast.Tuple, ast.BinOp)):
            return set().union(*(trace(child) for child in ast.iter_child_nodes(expr)))
        return set()

    def helper(self, fn, bound, clients, depth):
        aliases = self.scope.aliases.copy()
        for name in bound:
            aliases.pop(name, None)
        aliases.update(clients)
        return self.returned(fn.body, bound, aliases, depth)

    def returned(self, body, bound, aliases, depth):
        for stmt in body:
            if isinstance(stmt, ast.Return):
                return self.origins(stmt.value, bound, aliases, depth)
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                aliases.update(imports(stmt))
            elif isinstance(stmt, (ast.With, ast.AsyncWith)) and len(stmt.items) == 1:
                item = stmt.items[0]
                client = alias_for(item.context_expr, aliases)
                if not (client in {"requests", "httpx"} and isinstance(item.optional_vars, ast.Name)):
                    return set()
                aliases[item.optional_vars.id] = client
                if stmt.body and isinstance(stmt.body[-1], ast.Return):
                    return self.returned(stmt.body, bound, aliases, depth)
                self.returned(stmt.body, bound, aliases, depth)
            elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                if len(targets) != 1 or not isinstance(targets[0], ast.Name):
                    return set()
                name = targets[0].id
                bound[name] = self.origins(stmt.value, bound, aliases, depth)
                alias = alias_for(stmt.value, aliases)
                aliases.pop(name, None)
                if alias:
                    aliases[name] = alias
            elif not isinstance(stmt, ast.Expr):
                return set()
        return set()


def finding(file: str, origin: Origin, invocation: int, agent: str, cap: Capability) -> Finding:
    trace = (
        Step("source", file, origin.line, "External page text"),
        *(Step("helper", file, line, f"Return from {name}") for line, name in origin.via),
        Step("message", file, origin.message or invocation, "Message content"),
        Step("invoke", file, invocation, f"Input to {agent}"),
        Step("registration", cap.registration_file or file, cap.registration, f"{agent} has {cap.tool}"),
        *(Step("helper", cap.file or file, line, f"Call to {name}") for line, name in cap.via),
        Step("operation", cap.file or file, cap.operation, cap.risk.label),
    )
    note = ("A recognized approval guard restricts this action." if cap.guarded
            else f"Review the operation in {cap.risk.rule}.")
    return Finding(
        "AGT006", file, invocation, "External content reaches a tool-enabled agent",
        f"Available capability: {cap.risk.label}. {note}",
        "Remove unnecessary tools or enforce authorization outside the model.",
        severity="medium" if cap.guarded else cap.risk.severity, confidence="medium", trace=trace,
    )
