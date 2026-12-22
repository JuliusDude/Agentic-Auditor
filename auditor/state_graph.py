"""Bounded static interpretation of explicitly imported LangGraph builders."""

from dataclasses import dataclass


@dataclass
class Builder:
    line: int
    compiled: bool = False


def constructor(call, scope):
    return scope.imported_symbol(call.func) in {"langgraph.graph.StateGraph", "langgraph.graph.state.StateGraph"}
