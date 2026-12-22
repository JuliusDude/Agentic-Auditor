"""Bounded static interpretation of explicitly imported LangGraph builders."""

import ast
from dataclasses import dataclass, field

from .detectors.tools import Capability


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
