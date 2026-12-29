"""Static analysis of straight-line agent setup and registered capabilities."""

import ast
from dataclasses import dataclass, field, replace

from . import state_graph
from .detectors import flows, operations, tools
from .detectors.local_methods import local_transforms
from .detectors.resolution import alias_for, unpack
from .finding import Finding, Step
from .frameworks import LANGCHAIN, OPENAI, PYDANTIC, TOOL_BASES, Adapter
from .project import AmbiguousImport, ImportBinding, Module, ProjectIndex


# Inheritance chains deeper than this are treated as unresolved.
MAX_BASE_DEPTH = 8
FASTMCP = {"mcp.server.fastmcp.FastMCP", "fastmcp.FastMCP"}
MCP_ADAPTER = "langchain.mcp.MCPAdapter"


class ResolvedTool(ast.expr):
    """A tool function found statically behind a runtime tool list."""

    _fields = ()

    def __init__(self, owner, fn, site):
        super().__init__(lineno=site.lineno, col_offset=site.col_offset)
        self.owner, self.fn = owner, fn
# Tool registration styles the scanner recognizes but cannot analyze yet.
# Each one produces a partial-scan diagnostic so a tool behind it cannot pass silently.
UNSUPPORTED_REGISTRATIONS = {
    "langgraph.prebuilt.create_react_agent",
    "langgraph.prebuilt.chat_agent_executor.create_react_agent",
    "langchain_core.tools.StructuredTool.from_function",
    "langchain_core.tools.structured.StructuredTool.from_function",
    "langchain.tools.StructuredTool.from_function",
    "langchain_core.tools.Tool.from_function",
    "langchain.tools.Tool.from_function",
    "crewai.Agent",
    "smolagents.CodeAgent",
    "smolagents.ToolCallingAgent",
    "smolagents.Tool.from_space",
    "llama_index.core.tools.FunctionTool.from_defaults",
    "llama_index.core.agent.ReActAgent",
    "llama_index.core.agent.workflow.FunctionAgent",
    "autogen.register_function",
    "autogen.agentchat.register_function",
    "autogen_agentchat.agents.AssistantAgent",
}
UNSUPPORTED_DECORATORS = {
    "crewai.tools.tool",
    "crewai_tools.tool",
    "smolagents.tool",
}
SDK_ENTRY_POINTS = {
    "langgraph.graph.StateGraph",
    "deepagents.create_deep_agent",
    "agents.Agent",
    "agents.Runner.run",
    "agents.Runner.run_sync",
    "agents.Runner.run_streamed",
    "pydantic_ai.Agent",
}


@dataclass
class AgentBinding:
    adapter: Adapter
    capabilities: list[tools.Capability]
    children: dict[str, tuple[int, "AgentBinding"]] = field(default_factory=dict)
    deps_type: str | None = None
    registered: set[ast.AST] = field(default_factory=set)
    results: list[tuple[str, int, flows.Origin, str]] = field(default_factory=list)

    def add_tool(self, agent, fn, caps, scope, warn):
        if fn in self.registered:
            return
        self.registered.add(fn)
        for file, line, origin, producer in self.results:
            for cap in caps:
                yield flows.result_finding(file, line, origin, agent, producer, cap)
        origins, line = flows.Sources(scope, warn).tool_result(fn)
        for origin in origins:
            if origin.source_object:
                continue
            self.results.append((scope.file, line, origin, fn.name))
            for cap in self.capabilities:
                yield flows.result_finding(scope.file, line, origin, agent, fn.name, cap)
        self.capabilities.extend(caps)


@dataclass
class Scope:
    aliases: dict[str, str] = field(default_factory=dict)
    fixed_maps: set[str] = field(default_factory=set)
    functions: dict = field(default_factory=dict)
    lists: dict = field(default_factory=dict)
    servers: set[str] = field(default_factory=set)
    mcp_clients: set[str] = field(default_factory=set)
    mcp_tools: dict[str, tuple] = field(default_factory=dict)
    maps: dict[str, ast.Dict] = field(default_factory=dict)
    tool_nodes: dict[str, ast.Call] = field(default_factory=dict)
    graphs: dict[str, state_graph.Builder] = field(default_factory=dict)
    classes: dict[str, ast.ClassDef] = field(default_factory=dict)
    tool_classes: dict[str, ast.ClassDef] = field(default_factory=dict)
    agents: dict[str, AgentBinding] = field(default_factory=dict)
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

    def fork(self):
        copies = {id(agent): replace(agent, capabilities=agent.capabilities.copy(), results=agent.results.copy(),
                                     registered=agent.registered.copy())
                  for agent in self.agents.values()}
        graphs = {id(g): g.snapshot() for g in self.graphs.values()}
        return Scope(servers=self.servers.copy(), mcp_clients=self.mcp_clients.copy(), mcp_tools=self.mcp_tools.copy(),
                     maps=self.maps.copy(), tool_nodes=self.tool_nodes.copy(),
                     graphs={n: graphs[id(g)] for n, g in self.graphs.items()},
                     aliases=self.aliases.copy(), fixed_maps=self.fixed_maps.copy(),
                     functions=self.functions.copy(), lists=self.lists.copy(),
                     classes=self.classes.copy(), tool_classes=self.tool_classes.copy(), imports=self.imports.copy(),
                     agents={name: copies[id(agent)] for name, agent in self.agents.items()},
                     origins=self.origins.copy(), module=self.module, project=self.project)

    def forget(self, name):
        self.aliases.pop(name, None)
        self.imports.pop(name, None)
        self.tool_classes.pop(name, None)
        self.classes.pop(name, None)
        self.servers.discard(name)
        self.mcp_clients.discard(name)
        self.mcp_tools.pop(name, None)
        self.maps.pop(name, None)
        self.graphs.pop(name, None)
        self.tool_nodes.pop(name, None)
        self.fixed_maps.discard(name)
        for bindings in (self.functions, self.lists, self.agents, self.origins):
            bindings.pop(name, None)

    def imported_symbol(self, expr):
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
        return ".".join(parts)

    def bind_class(self, node):
        is_tool = any(
            self.imported_symbol(base) in TOOL_BASES
            or (isinstance(base, ast.Name) and base.id in self.tool_classes)
            for base in node.bases
        )
        self.forget(node.name)
        self.classes[node.name] = node
        if is_tool:
            self.tool_classes[node.name] = node
        return is_tool

    def instance_methods(self, node, warn):
        """Map `@tool.<name>` to the method an instance of `node` would call.

        Bases are searched depth first, left to right. A base that cannot be
        resolved inside the scan could define any method, so the search stops
        there: later bases stay hidden and their names keep the conservative
        treatment of unknown calls. Each method carries its defining scope.
        """
        methods = {}
        seen = {id(node)}

        def collect(scope, cls, depth):
            for fn in cls.body:
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods.setdefault(f"@tool.{fn.name}", (scope, fn))
            for base in cls.bases:
                resolved = None if depth >= MAX_BASE_DEPTH else scope.base_class(base, warn)
                if resolved is None:
                    return False
                base_scope, base_cls = resolved
                if id(base_cls) in seen:
                    continue
                seen.add(id(base_cls))
                if not collect(base_scope, base_cls, depth + 1):
                    return False
            return True

        collect(self, node, 0)
        return methods

    def base_class(self, expr, warn):
        if isinstance(expr, ast.Name) and expr.id in self.classes:
            return self, self.classes[expr.id]
        if self.project is None:
            return None
        try:
            resolved = self.project.resolve(expr, self.imports, kinds=(ast.ClassDef,))
        except AmbiguousImport as error:
            warn(expr, f"ambiguous base class module: {error}")
            return None
        if resolved is None:
            return None
        owner, cls = resolved
        scope = module_scope(owner, self.project)
        # Bases of an imported class resolve in its own module.
        for stmt in owner.tree.body:
            if isinstance(stmt, ast.ClassDef) and stmt.lineno < cls.lineno:
                scope.classes[stmt.name] = stmt
        return scope, cls

    def sdk_entry_point(self, expr):
        symbol = self.imported_symbol(expr)
        return symbol if symbol in SDK_ENTRY_POINTS else None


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


def unregistered_findings(project: ProjectIndex, diagnostics: list[str]):
    """Inspect decorated tools that no recognized registration used.

    Like standalone BaseTool classes, these are analyzed with registration
    marked unconfirmed, so a risky tool body cannot pass silently.
    """
    seen = set()
    for module, fn in project.tool_definitions:
        if id(fn) in project.registered or id(fn) in seen:
            continue
        seen.add(id(fn))
        scope = module_scope(module, project)

        def warn(node, reason, diagnostic_file=None, file=module.file):
            diagnostics.append(f"{diagnostic_file or file}:{node.lineno}: {reason}")

        local = set(local_transforms(module.tree))
        for cap in tools.inspect_tool(fn, fn.lineno, False, scope, warn, local, file=module.file):
            if not cap.guarded or cap.risk.severity == "low":
                yield tools.finding(module.file, cap, None, fn, scope.aliases, unregistered=True)


def analyze(file: str, tree: ast.Module, source: str | None, diagnostics: list[str],
            project: ProjectIndex | None = None):
    transforms = local_transforms(tree)
    module = project.modules[file] if project is not None else Module(file, tree, source)

    def warn(node, reason, diagnostic_file=None):
        diagnostics.append(f"{diagnostic_file or file}:{node.lineno}: {reason}")

    def instance_binding(method, scope):
        if isinstance(method, ast.Attribute) and isinstance(method.value, ast.Name):
            binding = scope.agents.get(method.value.id)
            if binding and binding.adapter is PYDANTIC:
                return binding
        return None

    def register_decorated(fn, scope, has_store):
        for decorator in fn.decorator_list:
            symbol = scope.imported_symbol(decorator.func if isinstance(decorator, ast.Call) else decorator)
            if symbol in UNSUPPORTED_DECORATORS:
                warn(decorator, f"unsupported tool registration: {symbol}")
                continue
            method = decorator.func if isinstance(decorator, ast.Call) else decorator
            if (isinstance(method, ast.Attribute) and method.attr == "tool"
                    and isinstance(method.value, ast.Name) and method.value.id in scope.servers):
                if len(fn.decorator_list) != 1:
                    warn(decorator, "unsupported stacked MCP tool decorators")
                local = {name for name, line in transforms.items() if line < fn.lineno}
                for cap in tools.inspect_tool(fn, decorator.lineno, has_store, scope, warn,
                                              local, file=file, registration_file=file):
                    if not cap.guarded or cap.risk.severity == "low":
                        yield tools.finding(file, cap, source, fn, scope.aliases)
                continue
            method = PYDANTIC.tool_method(decorator)
            binding = instance_binding(method, scope)
            if not binding:
                continue
            if len(fn.decorator_list) > 1 or (isinstance(decorator, ast.Call) and decorator.args):
                warn(decorator, "unsupported Pydantic tool decorator")
                continue
            local = {name for name, line in transforms.items() if line < fn.lineno}
            methods = None
            if method.attr == "tool":
                methods = PYDANTIC.dependencies(fn, binding.deps_type, scope.classes)
            caps = tools.inspect_tool(fn, decorator.lineno, has_store, scope, warn, local,
                                      file=file, registration_file=file,
                                      context_first=method.attr == "tool", methods=methods)
            yield from binding.add_tool(method.value.id, fn, caps, scope, warn)
            for cap in caps:
                if not cap.guarded or cap.risk.severity == "low":
                    yield tools.finding(file, cap, source, fn, scope.aliases)

    warned_loops = set()

    def static_server_tools(call, scope):
        """Tools of an in-process FastMCP server passed to MCPAdapter, or None.

        Only a factory that creates one server, registers nested functions with a
        single `@server.tool` decorator and returns that server is resolved.
        """
        if len(call.args) != 1 or call.keywords:
            return None
        factory = call.args[0]
        if not isinstance(factory, ast.Call) or factory.args or factory.keywords:
            return None
        helper = scope.helper(factory.func, scope.functions, scope.imports, warn)
        if helper is None:
            return None
        owner_scope, fn = helper
        server, found = None, []
        for stmt in fn.body:
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
                continue
            if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and server is None:
                targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                if (len(targets) == 1 and isinstance(targets[0], ast.Name) and isinstance(stmt.value, ast.Call)
                        and owner_scope.imported_symbol(stmt.value.func) in FASTMCP):
                    server = targets[0].id
                    continue
                return None
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and server is not None:
                decorator = stmt.decorator_list[0] if len(stmt.decorator_list) == 1 else None
                method = decorator.func if isinstance(decorator, ast.Call) else decorator
                if not (isinstance(method, ast.Attribute) and method.attr == "tool"
                        and isinstance(method.value, ast.Name) and method.value.id == server):
                    return None
                found.append(stmt)
                continue
            if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Name) and stmt.value.id == server:
                return tuple((owner_scope.module, tool) for tool in found)
            return None
        return None

    def register_tools(registration, value, scope, binding, target, deep_entry=False):
        adapter = binding.adapter
        for ref in registration.elts:
            owner = module
            if isinstance(ref, ResolvedTool):
                owner, fn, store = ref.owner, ref.fn, False
                tool_scope = scope if owner is module else module_scope(owner, project)
                local = set(local_transforms(owner.tree))
            elif isinstance(ref, ast.Name) and ref.id in scope.functions:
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

            if adapter is OPENAI:
                decorators = fn.decorator_list
                if len(decorators) != 1 or not adapter.is_tool_decorator(decorators[0], tool_scope.aliases):
                    warn(ref, "unsupported OpenAI tool decorator")
                    continue
            if project is not None:
                project.registered.add(id(fn))
            caps = tools.inspect_tool(fn, value.lineno, store, tool_scope, warn,
                                      local, file=owner.file, registration_file=file)
            if deep_entry and fn not in warned_loops:
                # Trace the result once without diagnostics; add_tool reports those.
                probe = flows.Sources(tool_scope, lambda *args, **kwargs: None)
                probe.tool_result(fn)
                if probe.unsupported_loops:
                    warned_loops.add(fn)
                    warn(fn, "unsupported loop in Deep Agents tool result", owner.file)
            yield from binding.add_tool(target, fn, caps, tool_scope, warn)
            for cap in caps:
                if not cap.guarded or cap.risk.severity == "low":
                    yield tools.finding(owner.file, cap, owner.source, fn, tool_scope.aliases)

    def register_deep(call, scope, target):
        options = {kw.arg: kw.value for kw in call.keywords}
        if not target or not {"tools", "subagents"} & options.keys():
            warn(call, "unsupported agent SDK entry point: deepagents.create_deep_agent")
            return
        if None in options:
            warn(call, "dynamic Deep Agents options")

        def items(expr):
            return scope.lists.get(expr.id) if isinstance(expr, ast.Name) else expr

        parent = AgentBinding(LANGCHAIN, [])
        registration = items(options.get("tools", ast.List(elts=[])))
        if isinstance(registration, (ast.List, ast.Tuple)):
            yield from register_tools(registration, call, scope, parent, target, True)
        else:
            warn(call, "unresolved Deep Agents tools")
        children = items(options.get("subagents", ast.List(elts=[])))
        if not isinstance(children, (ast.List, ast.Tuple)):
            warn(call, "unresolved subagent list")
        else:
            for ref in children.elts:
                config = scope.maps.get(ref.id) if isinstance(ref, ast.Name) else ref
                if not isinstance(config, ast.Dict) or not all(isinstance(k, ast.Constant) for k in config.keys):
                    warn(ref, "unresolved subagent")
                    continue
                spec = {key.value: val for key, val in zip(config.keys, config.values)}
                name = spec.get("name")
                refs = items(spec.get("tools"))
                if (not isinstance(name, ast.Constant) or not isinstance(name.value, str)
                        or name.value in parent.children or not isinstance(refs, (ast.List, ast.Tuple))):
                    warn(ref, "unresolved subagent name or tools")
                    continue
                child = AgentBinding(LANGCHAIN, [])
                parent.children[name.value] = (config.lineno, child)
                yield from register_tools(refs, spec["tools"], scope, child, name.value, True)
                for owner, line, origin, producer in child.results:
                    trace = flows.source_trace(owner, origin) + (
                        Step("tool_result", owner, line, f"Return from {producer} to {name.value}"),
                        Step("tool_result", file, config.lineno, f"Possible return from {name.value} to {target}"),
                    )
                    for cap in parent.capabilities:
                        yield flows.linked_finding(owner, line, target, cap, trace)
        scope.agents[target] = parent

    def warn_unhandled_calls(node, scope, handled=None):
        for call in ast.walk(node):
            if not isinstance(call, ast.Call) or call is handled:
                continue
            method = call.func
            sdk = scope.sdk_entry_point(method)
            symbol = scope.imported_symbol(method)
            if sdk is not None:
                warn(call, f"unsupported agent SDK entry point: {sdk}")
            elif symbol in UNSUPPORTED_REGISTRATIONS:
                warn(call, f"unsupported tool registration: {symbol}")
            elif isinstance(method, ast.Attribute) and method.attr == "bind_tools":
                warn(call, "unsupported tool registration: bind_tools")
            elif (isinstance(method, ast.Attribute) and isinstance(method.value, ast.Name)
                  and method.value.id in scope.mcp_clients and method.attr in {"get_tools", "list_tools"}):
                warn(call, "runtime MCP tool discovery")
            elif (isinstance(method, ast.Attribute) and isinstance(method.value, ast.Name)
                  and method.value.id in scope.servers and method.attr in {"add_tool", "tool", "mount"}):
                warn(call, "unresolved MCP tool registration")
            elif state_graph.receiver(call, scope):
                warn(call, "unsupported nested graph call")
            elif instance_binding(method, scope) and method.attr in {
                "run", "run_sync", "run_stream", "run_stream_sync", "iter", "tool", "tool_plain",
            }:
                warn(call, f"unsupported Pydantic agent call: {method.attr}")
            elif LANGCHAIN.is_factory(operations.qualified(method, scope.aliases)):
                warn(call, "unsupported agent registration")
            elif invocation := LANGCHAIN.invocation_name(call):
                name, method_name = invocation
                if name in scope.agents:
                    warn(call, f"unsupported agent invocation: {method_name}")

    def main_guard(test):
        if not isinstance(test, ast.Compare) or len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
            return False
        left, right = test.left, test.comparators[0]
        if isinstance(left, ast.Constant):
            left, right = right, left
        return (isinstance(left, ast.Name) and left.id == "__name__"
                and isinstance(right, ast.Constant) and right.value == "__main__")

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
            pydantic_scope = any(agent.adapter is PYDANTIC for agent in scope.agents.values())
            if isinstance(statement, ast.If) and (main_guard(statement.test) or pydantic_scope):
                warn_unhandled_calls(statement.test, scope)
                for branch in (statement.body, statement.orelse):
                    child = scope.fork()
                    yield from visit(branch, child, has_store)
                    if not main_guard(statement.test):
                        for name in child.agents.keys() | scope.agents.keys():
                            if child.agents.get(name) != scope.agents.get(name):
                                warn(statement, f"conditional agent binding: {name}")
                continue
            if isinstance(statement, (ast.With, ast.AsyncWith)) and all(
                    isinstance(item.context_expr, ast.Call)
                    and scope.imported_symbol(item.context_expr.func) == MCP_ADAPTER for item in statement.items):
                for item in statement.items:
                    resolved = static_server_tools(item.context_expr, scope)
                    if isinstance(item.optional_vars, ast.Name):
                        scope.forget(item.optional_vars.id)
                        if resolved is None:
                            warn(item.context_expr, "runtime MCP tool discovery")
                        else:
                            scope.mcp_tools[item.optional_vars.id] = resolved
                yield from visit(statement.body, scope, has_store)
                continue
            if isinstance(statement, (ast.With, ast.AsyncWith)):
                clients = [alias_for(item.context_expr, scope.aliases) for item in statement.items]
                openers = [flows.is_page_opener(item.context_expr, scope.aliases) for item in statement.items]
                if pydantic_scope or all(client in {"requests", "httpx"} or opener
                                         for client, opener in zip(clients, openers)):
                    for item, client, opener in zip(statement.items, clients, openers):
                        warn_unhandled_calls(item.context_expr, scope)
                        if isinstance(item.optional_vars, ast.Name):
                            origins = flows.Sources(scope, warn).origins(item.context_expr) if opener else set()
                            scope.forget(item.optional_vars.id)
                            if client:
                                scope.aliases[item.optional_vars.id] = client
                            if origins:
                                scope.origins[item.optional_vars.id] = origins
                    yield from visit(statement.body, scope, has_store)
                    continue
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield from register_decorated(statement, scope, has_store)
                if project is not None and any(
                        adapter.is_tool_decorator(decorator, scope.aliases)
                        for adapter in (LANGCHAIN, OPENAI) for decorator in statement.decorator_list):
                    project.tool_definitions.append((module, statement))
                scope.forget(statement.name)
                scope.functions[statement.name] = (statement, has_store)
                # Function bodies are analyzed independently. A registration inside
                # an uncalled function must not mutate an outer agent.
                nested = scope.fork()
                args = statement.args
                params = {a.arg for a in args.args + args.posonlyargs + args.kwonlyargs}
                for param in params:
                    nested.forget(param)
                yield from visit(statement.body, nested, "approvals" in params)
                continue
            if isinstance(statement, ast.ClassDef):
                if scope.bind_class(statement):
                    local = {name for name, line in transforms.items() if line < statement.lineno}
                    yield from tools.standalone_findings(statement, scope, warn, local)
                warn_unhandled_calls(statement, scope)
                continue
            if (isinstance(statement, ast.Assign) and len(statement.targets) == 1
                    and isinstance(statement.targets[0], (ast.List, ast.Tuple))):
                sources = flows.Sources(scope, warn)
                pairs = [(t, sources.origins(e)) for t, e in unpack(statement.targets[0], statement.value)]
                for item, origins in pairs:
                    if isinstance(item, ast.Name):
                        scope.forget(item.id)
                        scope.origins[item.id] = origins
                    elif origins:
                        warn(item, "unsupported content assignment target")
                warn_unhandled_calls(statement.value, scope)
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
            symbol = scope.imported_symbol(value.func) if isinstance(value, ast.Call) else None
            if target and (symbol in {"mcp.server.fastmcp.FastMCP", "fastmcp.FastMCP"}
                           or isinstance(value, ast.Name) and value.id in scope.servers):
                scope.forget(target)
                scope.servers.add(target)
                continue
            listed = value.value if isinstance(value, ast.Await) else None
            if (target and isinstance(listed, ast.Call) and not listed.args and not listed.keywords
                    and isinstance(listed.func, ast.Attribute) and listed.func.attr == "list_tools"
                    and isinstance(listed.func.value, ast.Name) and listed.func.value.id in scope.mcp_tools):
                found = scope.mcp_tools[listed.func.value.id]
                scope.forget(target)
                scope.lists[target] = ast.List(elts=[ResolvedTool(owner, fn, value) for owner, fn in found])
                continue
            if target and symbol in {"langchain_mcp_adapters.client.MultiServerMCPClient", "mcp.ClientSession"}:
                scope.forget(target)
                scope.mcp_clients.add(target)
                continue
            if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
                    and isinstance(value.func.value, ast.Name) and value.func.value.id in scope.servers
                    and value.func.attr == "add_tool"):
                ref = value.args[0] if value.args else next(
                    (kw.value for kw in value.keywords if kw.arg in {"fn", "tool"}), None)
                if ref is None:
                    warn(value, "unresolved MCP tool registration")
                else:
                    yield from register_tools(ast.List(elts=[ref]), value, scope,
                                              AgentBinding(LANGCHAIN, []), value.func.value.id)
                if target:
                    scope.forget(target)
                continue
            if target and isinstance(value, ast.Call) and state_graph.constructor(value, scope):
                scope.forget(target)
                scope.graphs[target] = state_graph.Builder(value.lineno)
                continue
            if target and isinstance(value, ast.Name) and value.id in scope.graphs:
                builder = scope.graphs[value.id]
                scope.forget(target)
                scope.graphs[target] = builder
                continue
            if target and state_graph.tool_node(value, scope):
                scope.forget(target)
                scope.tool_nodes[target] = value
                continue
            graph_call = value.value if isinstance(value, ast.Await) else value
            builder = state_graph.receiver(graph_call, scope)
            if builder and builder.compiled:
                if graph_call.func.attr == ("invoke" if value is graph_call else "ainvoke"):
                    yield from builder.invoke(graph_call, scope, warn)
                else:
                    warn(graph_call, "unsupported compiled graph method")
                if target:
                    scope.forget(target)
                continue
            if builder and graph_call.func.attr == "compile":
                builder.validate(graph_call, scope, warn)
                if target:
                    scope.forget(target)
                    scope.graphs[target] = builder.snapshot()
                    scope.graphs[target].compiled = True
                continue
            if builder and graph_call is value and value.func.attr in {
                "add_edge", "set_entry_point", "set_finish_point", "add_conditional_edges",
            }:
                if value.func.attr == "add_conditional_edges":
                    builder.conditional(value, scope, warn)
                else:
                    builder.add_edge(value, scope, warn)
                if target:
                    scope.forget(target)
                    scope.graphs[target] = builder
                continue
            if builder and graph_call is value and value.func.attr == "add_node":
                node = builder.add_node(value, scope, warn)
                if node and node.tools is not None:
                    binding = AgentBinding(LANGCHAIN, [])
                    yield from register_tools(node.tools, value, scope, binding, node.name)
                    node.capabilities = binding.capabilities
                if target:
                    scope.forget(target)
                    scope.graphs[target] = builder
                continue
            sources = flows.Sources(scope, warn)
            factory = operations.qualified(value.func, scope.aliases) if isinstance(value, ast.Call) else None
            deep_entry = (factory == "deepagents.create_deep_agent"
                          and scope.sdk_entry_point(value.func) is not None)
            sdk = scope.sdk_entry_point(value.func) if isinstance(value, ast.Call) else None
            adapter = next((a for a in (OPENAI, PYDANTIC) if a.is_factory(sdk)), LANGCHAIN)
            if adapter is not LANGCHAIN or LANGCHAIN.is_factory(factory) or deep_entry:
                warn_unhandled_calls(value, scope, handled=value)
                if deep_entry:
                    if target:
                        scope.forget(target)
                    yield from register_deep(value, scope, target)
                    continue
                if adapter is OPENAI:
                    for kw in value.keywords:
                        if kw.arg == "handoffs" and not (
                            isinstance(kw.value, (ast.List, ast.Tuple)) and not kw.value.elts
                        ):
                            warn(kw, "unsupported OpenAI handoffs")
                registration = adapter.registration(value)
                if isinstance(registration, ast.Name):
                    registration = scope.lists.get(registration.id)
                if target:
                    scope.forget(target)
                if not target or not isinstance(registration, (ast.List, ast.Tuple)):
                    warn(value, "unresolved agent or tool list")
                    continue
                binding = AgentBinding(adapter, [])
                if adapter is PYDANTIC:
                    binding.deps_type = next((kw.value.id for kw in value.keywords
                                              if kw.arg == "deps_type" and isinstance(kw.value, ast.Name)), None)
                yield from register_tools(registration, value, scope, binding, target)
                scope.agents[target] = binding
                continue
            call = value.value if isinstance(value, ast.Await) else value
            handled = None
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and isinstance(call.func.value, ast.Name)):
                name = call.func.value.id
                if call is value and name in scope.lists and call.func.attr in {
                    "append", "extend", "insert", "pop", "remove", "clear",
                }:
                    if call.func.attr == "append" and call.args:
                        added = sources.origins(call.args[0])
                        scope.origins[name] = scope.origins.get(name, set()) | added
                    # A mutated list is no longer a supported literal tool registration.
                    scope.lists[name] = None
            invocation = None
            if isinstance(call, ast.Call):
                symbol = scope.sdk_entry_point(call.func)
                binding = instance_binding(call.func, scope)
                adapter = binding.adapter if binding else (OPENAI if symbol else LANGCHAIN)
                invocation = adapter.invocation(call, call is not value, symbol)
            if (invocation and invocation[0] in scope.agents
                    and scope.agents[invocation[0]].adapter is adapter):
                name, payload = invocation
                handled = call
                if (payload is None or any(isinstance(arg, ast.Starred) for arg in call.args)
                        or any(kw.arg is None for kw in call.keywords)):
                    warn(call, f"unresolved agent invocation input: {call.func.attr}")
                else:
                    for origin in sources.origins(payload):
                        if origin.is_content:
                            agent = scope.agents[name]
                            for child, (line, delegate) in agent.children.items():
                                trace = flows.source_trace(file, origin) + (
                                    Step("message", origin.message_file or file,
                                         origin.message or call.lineno, "Message content"),
                                    Step("invoke", file, call.lineno, f"Input to {name}"),
                                    Step("delegation", file, line, f"{name} may delegate to {child}"),
                                )
                                for cap in delegate.capabilities:
                                    yield flows.linked_finding(file, call.lineno, child, cap, trace)
                            for cap in agent.capabilities:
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
                if isinstance(value, ast.Dict):
                    scope.maps[target] = value
                if operations.fixed_map(value):
                    scope.fixed_maps.add(target)

    yield from visit(tree.body, Scope(module=module, project=project))
