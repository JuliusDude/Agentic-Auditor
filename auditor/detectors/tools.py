import ast
from dataclasses import dataclass

from ..finding import Finding, Step
from ..fixes.generator import approval_preview, operation_preview
from .operations import Parameters, Risk


SEND = Risk(
    "AGT005", "Outbound send",
    "No recognized independent approval check precedes this send.",
    "Require a trusted one-time approval for the exact recipient and body.",
)


@dataclass(frozen=True)
class Capability:
    tool: str
    registration: int
    operation: int
    risk: Risk
    inputs: tuple[int, ...] = ()
    guarded: bool = False
    preview: bool = False
    via: tuple[tuple[str | None, int, str], ...] = ()
    file: str | None = None
    registration_file: str | None = None


def approved(fn, body, call, api):
    """Recognize a fail-closed consumption of the exact same recipient and body."""
    if (api not in {"outbox.send", "mailer.send"} or len(call.args) != 2 or call.keywords
            or not all(isinstance(arg, (ast.Name, ast.Constant)) for arg in call.args)):
        return False
    # The approval store must come from outside the tool's own argument list.
    if any((isinstance(n, ast.arg) and n.arg == "approvals")
           or (isinstance(n, ast.Name) and n.id == "approvals" and isinstance(n.ctx, ast.Store))
           for n in ast.walk(fn)):
        return False
    guard = body[0]
    if not (isinstance(guard, ast.If) and not guard.orelse and len(guard.body) == 1
            and isinstance(guard.test, ast.UnaryOp) and isinstance(guard.test.op, ast.Not)):
        return False
    stop = guard.body[0]
    if not (isinstance(stop, ast.Raise) or (isinstance(stop, ast.Return)
            and (stop.value is None or isinstance(stop.value, ast.Constant)))):
        return False
    check = guard.test.operand
    return (isinstance(check, ast.Call) and ast.unparse(check.func) == "approvals.consume"
            and not check.keywords and len(check.args) == 2
            and all(ast.dump(a) == ast.dump(b) for a, b in zip(check.args, call.args)))


def inspect_tool(fn, registration: int, has_store: bool, scope, warn,
                 local: set[str], *, file=None, registration_file=None) -> list[Capability]:
    """Match parameter-sensitive operations and independently check outbound sends."""
    found = []
    parameters = Parameters(fn, scope, warn, local)
    parameters.run()
    args = {arg.arg for arg in fn.args.args + fn.args.kwonlyargs + fn.args.posonlyargs}
    for owner, call, api, via, operation_file in parameters.sends:
        body = owner.body[int(ast.get_docstring(owner) is not None):]
        index = next((i for i, stmt in enumerate(body) if isinstance(stmt, (ast.Expr, ast.Return))
                      and stmt.value is call), None)
        if index is None:
            warn(call, "unsupported nested send operation", operation_file)
            continue
        demo_shape = (
            not via and has_store and args == {"recipient", "body"}
            and ast.unparse(call) == "outbox.send(recipient, body)"
            and not fn.args.vararg and not fn.args.kwarg
        )
        guarded = index == 1 and approved(owner, body, call, api)
        found.append(Capability(fn.name, registration, call.lineno, SEND,
                                guarded=guarded, preview=demo_shape and index == 0, via=via,
                                file=operation_file or file, registration_file=registration_file))
    for line, risk, inputs, via, operation_file in parameters.matches:
        found.append(Capability(fn.name, registration, line, risk, inputs, via=via,
                                file=operation_file or file, registration_file=registration_file))
    return found


def finding(file: str, capability: Capability, source: str | None, fn, aliases) -> Finding:
    line = capability.operation
    risk = capability.risk
    if capability.via:
        preview = None
    elif risk == SEND:
        preview = approval_preview(file, source, line) if capability.preview else None
    else:
        preview = operation_preview(file, source, line, risk.rule, fn, aliases)
    trace = tuple(Step("parameter", file, n, f"Tool input to {capability.tool}")
                  for n in capability.inputs)
    trace += tuple(Step("helper", via_file or file, n, f"Call to {name}")
                   for via_file, n, name in capability.via)
    if trace:
        trace += (Step("operation", capability.file or file, line, risk.label),)
    return Finding(
        risk.rule, capability.file or file, line, f"Registered tool: {risk.label}",
        risk.explanation, risk.guidance, severity=risk.severity,
        confidence="medium", trace=trace, suggested_fix=preview,
    )
