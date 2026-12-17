"""Conservative same-file analysis of straight-line LangChain agent setup."""

import ast
from dataclasses import dataclass, field

from .detectors import flows, operations, tools
from .detectors.local_methods import local_transforms
from .detectors.resolution import alias_for
from .finding import Finding
from .project import AmbiguousImport, ImportBinding, Module, ProjectIndex


AGENT_INVOCATIONS = {"invoke", "ainvoke"}
UNSUPPORTED_INVOCATIONS = {
    "batch", "abatch", "batch_as_completed", "abatch_as_completed",
    "stream", "astream", "astream_events", "astream_log",
}
UNSUPPORTED_SDK_ENTRY_POINTS = {
    "langgraph.graph.StateGraph",
    "deepagents.create_deep_agent",
    "agents.Agent",
    "agents.Runner.run",
    "agents.Runner.run_sync",
    "agents.Runner.run_streamed",
    "pydantic_ai.Agent",
}


@dataclass
class Scope:
    aliases: dict[str, str] = field(default_factory=dict)
    fixed_maps: set[str] = field(default_factory=set)
    functions: dict = field(default_factory=dict)
    lists: dict = field(default_factory=dict)
    agents: dict[str, list[tools.Capability]] = field(default_factory=dict)
    origins: dict[str, set[flows.Origin]] = field(default_factory=dict)
    imports: dict[str, ImportBinding] = field(default_factory=dict)
    module: Module | None = None
    project: ProjectIndex | None = None

    @property
    def file(self):
        return self.module.file if self.module else None

    def helper(self, expr, functions, imports, warn):
        if isinstance(expr, ast.Name) and expr.id in functions:
            return self, functions[expr.id][0]
        if self.project is not None:
            try:
                resolved = self.project.resolve(expr, imports)
            except AmbiguousImport as error:
                warn(expr, f"ambiguous helper module: {error}", self.file)
                return None
            if resolved is not None:
                owner, function = resolved
                return module_scope(owner, self.project), function
        return None

    def forget(self, name):
        self.aliases.pop(name, None)
        self.imports.pop(name, None)
        self.fixed_maps.discard(name)
        for bindings in (self.functions, self.lists, self.agents, self.origins):
            bindings.pop(name, None)

    def unsupported_sdk_entry_point(self, expr):
        if isinstance(expr, ast.Subscript):
            expr = expr.value
        attributes = []
        while isinstance(expr, ast.Attribute):
            attributes.append(expr.attr)
            expr = expr.value
        binding = self.imports.get(expr.id) if isinstance(expr, ast.Name) else None
        if binding is None or (self.project is not None and binding.module in self.project.by_name):
            return None
        parts = [binding.module, *([binding.member] if binding.member else []), *reversed(attributes)]
        symbol = ".".join(parts)
        return symbol if symbol in UNSUPPORTED_SDK_ENTRY_POINTS else None


def module_scope(module: Module, project: ProjectIndex | None) -> Scope:
    """Use the defining module's bindings when inspecting an imported tool."""
    scope = Scope(module=module, project=project)
    for stmt in module.tree.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            aliases = dict(operations.imports(stmt))
            imports = dict(module.imports(stmt))
            for name in aliases.keys() | imports.keys():
                scope.forget(name)
            scope.aliases.update(aliases)
            scope.imports.update(imports)
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scope.forget(stmt.name)
            scope.functions[stmt.name] = (stmt, False)
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            for target in stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]:
                if isinstance(target, ast.Name):
                    alias = alias_for(stmt.value, scope.aliases)
                    scope.forget(target.id)
                    if alias:
                        scope.aliases[target.id] = alias
                    if operations.fixed_map(stmt.value):
                        scope.fixed_maps.add(target.id)
    return scope


def analyze(file: str, tree: ast.Module, source: str | None, diagnostics: list[str],
            project: ProjectIndex | None = None):
    factories = {"create_agent", "langchain.agents.create_agent"}
    transforms = local_transforms(tree)
    module = project.modules[file] if project is not None else Module(file, tree, source)

    def warn(node, reason, diagnostic_file=None):
        diagnostics.append(f"{diagnostic_file or file}:{node.lineno}: {reason}")

    def warn_unhandled_calls(node, scope, handled=None):
        for call in ast.walk(node):
            if not isinstance(call, ast.Call) or call is handled:
                continue
            method = call.func
            sdk = scope.unsupported_sdk_entry_point(method)
            if sdk is not None:
                warn(call, f"unsupported agent SDK entry point: {sdk}")
            elif operations.qualified(method, scope.aliases) in factories:
                warn(call, "unsupported agent registration")
            elif (isinstance(method, ast.Attribute) and isinstance(method.value, ast.Name)
                  and method.value.id in scope.agents
                  and method.attr in AGENT_INVOCATIONS | UNSUPPORTED_INVOCATIONS):
                warn(call, f"unsupported agent invocation: {method.attr}")

    def visit(body, scope, has_store=False):
        for statement in body:
            if isinstance(statement, (ast.Import, ast.ImportFrom)):
                aliases = dict(operations.imports(statement))
                imports = dict(module.imports(statement))
                for name in aliases.keys() | imports.keys():
                    scope.forget(name)
                scope.aliases.update(aliases)
                scope.imports.update(imports)
                continue
            if isinstance(statement, (ast.With, ast.AsyncWith)) and len(statement.items) == 1:
                item = statement.items[0]
                client = alias_for(item.context_expr, scope.aliases)
                if client in {"requests", "httpx"} and isinstance(item.optional_vars, ast.Name):
                    scope.forget(item.optional_vars.id)
                    scope.aliases[item.optional_vars.id] = client
                    yield from visit(statement.body, scope, has_store)
                    continue
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                scope.forget(statement.name)
                scope.functions[statement.name] = (statement, has_store)
                nested = Scope(aliases=scope.aliases.copy(), fixed_maps=scope.fixed_maps.copy(),
                               functions=scope.functions.copy(), lists=scope.lists.copy(),
                               agents=scope.agents.copy(), imports=scope.imports.copy(),
                               module=module, project=project)
                args = statement.args
                params = {a.arg for a in args.args + args.posonlyargs + args.kwonlyargs}
                for param in params:
                    nested.forget(param)
                yield from visit(statement.body, nested, "approvals" in params)
                continue
            if isinstance(statement, ast.ClassDef):
                scope.forget(statement.name)
                warn_unhandled_calls(statement, scope)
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
            sources = flows.Sources(scope, warn)
            factory = operations.qualified(value.func, scope.aliases) if isinstance(value, ast.Call) else None
            deep_entry = (factory == "deepagents.create_deep_agent"
                          and scope.unsupported_sdk_entry_point(value.func) is not None)
            if factory in factories or deep_entry:
                warn_unhandled_calls(value, scope, handled=None if deep_entry else value)
                registration = next((k.value for k in value.keywords if k.arg == "tools"),
                                    value.args[1] if not deep_entry and len(value.args) > 1 else None)
                if isinstance(registration, ast.Name):
                    registration = scope.lists.get(registration.id)
                if target:
                    scope.forget(target)
                if not target or not isinstance(registration, (ast.List, ast.Tuple)):
                    if not deep_entry:
                        warn(value, "unresolved agent or tool list")
                    continue
                capabilities = []
                registered_functions = []
                for ref in registration.elts:
                    owner = module
                    if isinstance(ref, ast.Name) and ref.id in scope.functions:
                        fn, store = scope.functions[ref.id]
                        tool_scope = scope
                        local = {name for name, line in transforms.items() if line < value.lineno}
                    else:
                        try:
                            resolved = project.resolve(ref, scope.imports) if project is not None else None
                        except AmbiguousImport as error:
                            warn(ref, f"ambiguous registered tool module: {error}")
                            continue
                        if resolved is None:
                            warn(ref, "unresolved registered tool")
                            continue
                        owner, fn = resolved
                        store = False
                        tool_scope = module_scope(owner, project)
                        local = set(local_transforms(owner.tree))

                    registered_functions.append((owner, fn, tool_scope))
                    for cap in tools.inspect_tool(fn, value.lineno, store, tool_scope, warn,
                                                  local, file=owner.file, registration_file=file):
                        if deep_entry and not cap.sources:
                            continue
                        capabilities.append((fn, cap))
                        if not cap.guarded:
                            yield tools.finding(owner.file, cap, owner.source, fn, tool_scope.aliases)
                if deep_entry:
                    continue
                if capabilities:
                    for owner, fn, tool_scope in registered_functions:
                        origins, line = flows.Sources(tool_scope, warn).tool_result(fn)
                        for origin in origins:
                            if not origin.source_object:
                                for consumer, cap in capabilities:
                                    if consumer is not fn:
                                        yield flows.result_finding(owner.file, line, origin, target, fn.name, cap)
                scope.agents[target] = [cap for _, cap in capabilities]
                continue
            call = value.value if isinstance(value, ast.Await) else value
            handled = None
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and isinstance(call.func.value, ast.Name)):
                name = call.func.value.id
                if call is value and call.func.attr == "append" and name in scope.lists and call.args:
                    added = sources.origins(call.args[0])
                    scope.origins[name] = scope.origins.get(name, set()) | added
                    # A mutated list is no longer a supported literal tool registration.
                    scope.lists[name] = None
                payload = call.args[0] if call.args else next(
                    (k.value for k in call.keywords if k.arg == "input"), None)
                method = "invoke" if call is value else "ainvoke"
                if call.func.attr == method and name in scope.agents:
                    handled = call
                    if (payload is None or any(isinstance(arg, ast.Starred) for arg in call.args)
                            or any(kw.arg is None for kw in call.keywords)):
                        warn(call, f"unresolved agent invocation input: {method}")
                    else:
                        for origin in sources.origins(payload):
                            if not origin.is_content:
                                continue
                            for cap in scope.agents[name]:
                                yield flows.finding(file, origin, call.lineno, name, cap)
            warn_unhandled_calls(value, scope, handled)
            if target:
                origins = sources.origins(value)
                alias = alias_for(value, scope.aliases)
                agent_tools = scope.agents.get(value.id) if isinstance(value, ast.Name) else None
                scope.forget(target)
                if alias:
                    scope.aliases[target] = alias
                if agent_tools is not None:
                    scope.agents[target] = agent_tools
                scope.origins[target] = origins
                if isinstance(value, (ast.List, ast.Tuple)):
                    scope.lists[target] = value
                if operations.fixed_map(value):
                    scope.fixed_maps.add(target)

    yield from visit(tree.body, Scope(module=module, project=project))
