"""Bounded static interpretation of explicitly imported LangGraph builders."""

import ast
from collections import deque
from dataclasses import dataclass, field, replace

from .detectors.tools import Capability
from .detectors.flows import Sources, linked_finding, source_trace
from .finding import Step


@dataclass
class Node:
    name: str
    line: int
    action: ast.expr
    tools: ast.List | ast.Tuple | None = None
    capabilities: list[Capability] = field(default_factory=list)


def tool_node(expr, scope):
    return isinstance(expr, ast.Call) and scope.imported_symbol(expr.func) in {
        "langgraph.prebuilt.ToolNode", "langgraph.prebuilt.tool_node.ToolNode",
    }


def receiver(expr, scope):
    if (isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute)
            and isinstance(expr.func.value, ast.Name)):
        return scope.graphs.get(expr.func.value.id)
    return None


@dataclass
class Builder:
    line: int
    nodes: dict[str, Node] = field(default_factory=dict)

    edges: dict[str, list[str]] = field(default_factory=dict)

    compiled: bool = False

    def snapshot(self):
        return replace(self, nodes=self.nodes.copy(), edges={k: v.copy() for k, v in self.edges.items()})

    def invoke(self, call, scope, warn):
        payload = call.args[0] if call.args else next(
            (kw.value for kw in call.keywords if kw.arg == "input"), None)
        if isinstance(payload, ast.Name):
            payload = scope.maps.get(payload.id)
        if not isinstance(payload, ast.Dict):
            warn(call, "unresolved graph input")
            return
        fields = {}
        sources = Sources(scope, warn)
        for key, value in zip(payload.keys, payload.values):
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                fields[key.value] = sources.origins(value)
            else:
                warn(call, "dynamic graph input key")
        for path, origins in self.paths(fields, scope, warn):
            for origin in origins:
                if origin.is_content:
                    for cap in path[-1].capabilities:
                        agent = call.func.value.id
                        trace = source_trace(scope.file, origin) + (
                            Step("message", origin.message_file or scope.file,
                                 origin.message or call.lineno, "Graph message content"),
                            *(Step("graph_node", scope.file, node.line, f"{agent} node {node.name}")
                              for node in path),
                            Step("invoke", scope.file, call.lineno, f"Input to {agent}"),
                        )
                        yield linked_finding(scope.file, call.lineno, agent, cap, trace)

    def validate(self, call, scope, warn):
        if "__start__" not in self.edges:
            warn(call, "missing graph entry point")
        for start, destinations in self.edges.items():
            if (start != "__start__" and start not in self.nodes or
                    any(end != "__end__" and end not in self.nodes for end in destinations)):
                warn(call, "unknown graph edge endpoint")
        for node in self.nodes.values():
            if node.tools is None and not scope.helper(node.action, scope.functions, scope.imports, warn):
                warn(node.action, "unresolved graph action")

    def conditional(self, call, scope, warn):
        targets = []
        if len(call.args) >= 2:
            start, route = call.args[:2]
            mapping = call.args[2] if len(call.args) > 2 else next(
                (kw.value for kw in call.keywords if kw.arg == "path_map"), None)
            if isinstance(mapping, ast.Dict):
                targets = mapping.values
            elif isinstance(mapping, ast.List):
                targets = mapping.elts
            elif mapping is None and isinstance(route, ast.Name) and route.id in scope.functions:
                fn = scope.functions[route.id][0]
                targets = [item.value for item in ast.walk(fn) if isinstance(item, ast.Return)]
        if not targets or None in targets:
            warn(call, "unresolved conditional graph route")
            return
        for target in targets:
            edge = ast.copy_location(ast.Call(func=call.func, args=[start, target], keywords=[]), call)
            self.add_edge(edge, scope, warn)

    def add_edge(self, call, scope, warn):
        names = []
        for arg in call.args:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                names.append(arg.value)
            else:
                names.append({"langgraph.graph.START": "__start__", "langgraph.graph.END": "__end__"}
                             .get(scope.imported_symbol(arg)))
        if call.func.attr == "set_entry_point":
            names.insert(0, "__start__")
        elif call.func.attr == "set_finish_point":
            names.append("__end__")
        if len(names) != 2 or not all(names):
            warn(call, "unresolved graph edge")
            return
        self.edges.setdefault(names[0], []).append(names[1])

    def paths(self, state, scope, warn):
        pending = deque((name, state, ()) for name in self.edges.get("__start__", []))
        visited = set()
        while pending:
            name, fields, path = pending.popleft()
            if name == "__end__" or name not in self.nodes:
                continue
            key = (name, frozenset((k, frozenset(v)) for k, v in fields.items() if v))
            if key in visited:
                continue
            if len(visited) >= 256:
                warn(self.nodes[name].action, "graph analysis limit reached")
                break
            visited.add(key)
            node = self.nodes[name]
            path = (*path, node)
            if node.tools is not None:
                yield path, fields.get("messages", set())
            else:
                fields = updated_fields(node, fields, scope, warn)
            pending.extend((dest, fields, path) for dest in self.edges.get(name, []))

    def add_node(self, call, scope, warn):
        args = call.args
        if len(args) == 1 and isinstance(args[0], ast.Name):
            name, action = args[0].id, args[0]
        elif len(args) == 2 and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str):
            name, action = args[0].value, args[1]
        else:
            warn(call, "unresolved graph node")
            return None
        if name in self.nodes:
            warn(call, "duplicate graph node")
            return None
        if isinstance(action, ast.Name):
            action = scope.tool_nodes.get(action.id, action)
        node = Node(name, call.lineno, action)
        self.nodes[name] = node
        if tool_node(action, scope):
            refs = action.args[0] if action.args else next(
                (kw.value for kw in action.keywords if kw.arg == "tools"), None)
            if isinstance(refs, ast.Name):
                refs = scope.lists.get(refs.id)
            if isinstance(refs, (ast.List, ast.Tuple)):
                node.tools = refs
            else:
                warn(action, "unresolved ToolNode tools")
        return node


def constructor(call, scope):
    return scope.imported_symbol(call.func) in {"langgraph.graph.StateGraph", "langgraph.graph.state.StateGraph"}


def updated_fields(node, fields, scope, warn):
    """Evaluate direct local node returns with separate origins for each state key."""
    helper = scope.helper(node.action, scope.functions, scope.imports, warn)
    if not helper:
        warn(node.action, "unresolved graph action")
        return fields
    owner, fn = helper
    args = fn.args.posonlyargs + fn.args.args
    if not args:
        return fields
    state = args[0].arg
    bindings = dict(owner.origins)
    bindings.pop(state, None)
    sources = Sources(owner, warn)

    def origins(expr):
        result = set(sources.origins(expr, bindings))
        for part in ast.walk(expr):
            if (isinstance(part, ast.Subscript) and isinstance(part.value, ast.Name)
                    and part.value.id == state and isinstance(part.slice, ast.Constant)):
                result.update(fields.get(part.slice.value, ()))
        return result

    for stmt in fn.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            target = stmt.targets[0]
            if isinstance(target, ast.Name):
                bindings[target.id] = origins(stmt.value)
        elif isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Dict):
            updates = {}
            for key, expr in zip(stmt.value.keys, stmt.value.values):
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    updates[key.value] = origins(expr)
                else:
                    warn(stmt, "dynamic graph state key", owner.file)
            return {**fields, **updates}
    warn(node.action, "unresolved graph state update")
    return fields
