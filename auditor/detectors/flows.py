import ast
from dataclasses import dataclass

from ..finding import Finding, Step
from .tools import Capability


@dataclass(frozen=True)
class Origin:
    line: int
    message: int | None = None


def origins(expr: ast.AST, bindings: dict[str, set[Origin]], clients: set[str]) -> set[Origin]:
    """Propagate only through known expressions, never arbitrary helper calls."""
    if isinstance(expr, ast.Name):
        return bindings.get(expr.id, set())
    if isinstance(expr, ast.Call):
        if (isinstance(expr.func, ast.Attribute) and expr.func.attr == "get"
                and isinstance(expr.func.value, ast.Name) and expr.func.value.id in clients):
            return {Origin(expr.lineno)}
        return set()
    if isinstance(expr, ast.Dict):
        result = set()
        for key, value in zip(expr.keys, expr.values):
            if isinstance(key, ast.Constant) and key.value in ("messages", "content"):
                for origin in origins(value, bindings, clients):
                    result.add(Origin(origin.line, expr.lineno) if key.value == "content" else origin)
        return result
    if isinstance(expr, ast.Attribute) and expr.attr == "text":
        return origins(expr.value, bindings, clients)
    if isinstance(expr, (ast.JoinedStr, ast.FormattedValue, ast.List, ast.Tuple, ast.BinOp)):
        return set().union(*(origins(child, bindings, clients) for child in ast.iter_child_nodes(expr)))
    return set()


def finding(file: str, origin: Origin, invocation: int, agent: str, cap: Capability) -> Finding:
    trace = (
        Step("source", file, origin.line, "External page text"),
        Step("message", file, origin.message or invocation, "Message content"),
        Step("invoke", file, invocation, f"Input to {agent}"),
        Step("registration", file, cap.registration, f"{agent} has {cap.tool}"),
        Step("operation", file, cap.operation, "Outbound send"),
    )
    note = ("A recognized approval guard restricts this action." if cap.guarded
            else "Review the unguarded action in AGT005.")
    return Finding(
        "AGT006", file, invocation, "External content reaches a tool-enabled agent",
        f"The agent can request a send. {note}",
        "Remove unnecessary tools or enforce authorization outside the model.",
        severity="medium" if cap.guarded else "high", confidence="medium", trace=trace,
    )
