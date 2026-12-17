"""Conservative same-file analysis of straight-line LangChain agent setup."""

import ast
from dataclasses import dataclass, field

from .detectors import flows, tools
from .finding import Finding


AGENT_INVOCATIONS = {"invoke", "ainvoke"}
UNSUPPORTED_INVOCATIONS = {
    "batch", "abatch", "batch_as_completed", "abatch_as_completed",
    "stream", "astream", "astream_events", "astream_log",
}


@dataclass
class Scope:
    functions: dict = field(default_factory=dict)
    lists: dict = field(default_factory=dict)
    agents: dict[str, list[tools.Capability]] = field(default_factory=dict)
    origins: dict[str, set[flows.Origin]] = field(default_factory=dict)

    def forget(self, name):
        for bindings in (self.functions, self.lists, self.agents, self.origins):
            bindings.pop(name, None)


def analyze(file: str, tree: ast.Module, source: str | None, diagnostics: list[str]):
    clients = {"requests"}
    factories = {"create_agent", "langchain.agents.create_agent"}
    for statement in tree.body:
        if isinstance(statement, ast.Import):
            for alias in statement.names:
                if alias.name == "requests":
                    clients.add(alias.asname or alias.name)
        elif isinstance(statement, ast.ImportFrom) and statement.module == "langchain.agents":
            for alias in statement.names:
                if alias.name == "create_agent":
                    factories.add(alias.asname or alias.name)

    def warn(node, reason):
        diagnostics.append(f"{file}:{node.lineno}: {reason}")

    def warn_unhandled_calls(node, scope, handled=None):
        for call in ast.walk(node):
            if not isinstance(call, ast.Call) or call is handled:
                continue
            method = call.func
            if ast.unparse(method) in factories:
                warn(call, "unsupported agent registration")
            elif (isinstance(method, ast.Attribute) and isinstance(method.value, ast.Name)
                  and method.value.id in scope.agents
                  and method.attr in AGENT_INVOCATIONS | UNSUPPORTED_INVOCATIONS):
                warn(call, f"unsupported agent invocation: {method.attr}")

    def visit(body, scope, has_store=False):
        for statement in body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                scope.forget(statement.name)
                scope.functions[statement.name] = (statement, has_store)
                nested = Scope(functions=scope.functions.copy(), lists=scope.lists.copy(),
                               agents=scope.agents.copy())
                args = statement.args
                params = {a.arg for a in args.args + args.posonlyargs + args.kwonlyargs}
                for param in params:
                    nested.forget(param)
                yield from visit(statement.body, nested, "approvals" in params)
                continue
            target = None
            if (isinstance(statement, ast.Assign) and len(statement.targets) == 1
                    and isinstance(statement.targets[0], ast.Name)):
                target = statement.targets[0].id
            elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
                target = statement.target.id
            elif not isinstance(statement, (ast.Expr, ast.Return)):
                warn_unhandled_calls(statement, scope)
                continue
            value = statement.value
            if value is None:
                continue
            origins = flows.origins(value, scope.origins, clients)
            if isinstance(value, ast.Call) and ast.unparse(value.func) in factories:
                warn_unhandled_calls(value, scope, handled=value)
                registration = next((k.value for k in value.keywords if k.arg == "tools"),
                                    value.args[1] if len(value.args) > 1 else None)
                if isinstance(registration, ast.Name):
                    registration = scope.lists.get(registration.id)
                if target:
                    scope.forget(target)
                if not target or not isinstance(registration, (ast.List, ast.Tuple)):
                    warn(value, "unresolved agent or tool list")
                    continue
                capabilities = []
                for ref in registration.elts:
                    if not isinstance(ref, ast.Name) or ref.id not in scope.functions:
                        warn(ref, "unresolved registered tool")
                        continue
                    fn, store = scope.functions[ref.id]
                    for cap in tools.inspect_tool(fn, value.lineno, store, warn):
                        capabilities.append(cap)
                        if not cap.guarded:
                            yield tools.finding(file, cap, source)
                scope.agents[target] = capabilities
                continue
            call = value.value if isinstance(value, ast.Await) else value
            handled = None
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and isinstance(call.func.value, ast.Name)):
                name = call.func.value.id
                payload = call.args[0] if call.args else next(
                    (k.value for k in call.keywords if k.arg == "input"), None)
                method = "invoke" if call is value else "ainvoke"
                if call.func.attr == method and name in scope.agents:
                    handled = call
                    if (payload is None or any(isinstance(arg, ast.Starred) for arg in call.args)
                            or any(kw.arg is None for kw in call.keywords)):
                        warn(call, f"unresolved agent invocation input: {method}")
                    else:
                        for origin in flows.origins(payload, scope.origins, clients):
                            for cap in scope.agents[name]:
                                yield flows.finding(file, origin, call.lineno, name, cap)
            warn_unhandled_calls(value, scope, handled)
            if target:
                agent_tools = scope.agents.get(value.id) if isinstance(value, ast.Name) else None
                scope.forget(target)
                if agent_tools is not None:
                    scope.agents[target] = agent_tools
                scope.origins[target] = origins
                if isinstance(value, (ast.List, ast.Tuple)):
                    scope.lists[target] = value

    yield from visit(tree.body, Scope())
