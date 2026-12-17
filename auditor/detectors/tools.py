import ast
from dataclasses import dataclass

from ..finding import Finding
from ..fixes.generator import approval_preview


@dataclass(frozen=True)
class Capability:
    tool: str
    registration: int
    operation: int
    guarded: bool
    preview: bool


SEND_APIS = {"outbox.send", "smtp.sendmail", "smtp.send_message", "mailer.send"}


def inspect_tool(fn, registration: int, has_store: bool, warn) -> list[Capability]:
    """Match direct sends in registered tools. Trust only the known demo guard."""
    found = []
    args = {arg.arg for arg in fn.args.args + fn.args.kwonlyargs + fn.args.posonlyargs}
    body = fn.body[int(ast.get_docstring(fn) is not None):]
    for index, statement in enumerate(body):
        call = statement.value if isinstance(statement, (ast.Expr, ast.Return)) else None
        if not isinstance(call, ast.Call) or ast.unparse(call.func) not in SEND_APIS:
            if any(isinstance(node, ast.Call) and ast.unparse(node.func) in SEND_APIS
                   for node in ast.walk(statement)):
                warn(statement, "unsupported nested send operation")
            continue
        demo_shape = (
            has_store and args == {"recipient", "body"}
            and ast.unparse(call) == "outbox.send(recipient, body)"
            and not fn.args.vararg and not fn.args.kwarg
        )
        guarded = (
            demo_shape and index == 1 and isinstance(body[0], ast.If)
            and ast.unparse(body[0].test) == "not approvals.consume(recipient, body)"
            and not body[0].orelse and len(body[0].body) == 1
            and isinstance(body[0].body[0], ast.Return)
            and isinstance(body[0].body[0].value, ast.Constant)
        )
        found.append(Capability(fn.name, registration, call.lineno, guarded,
                                demo_shape and index == 0))
    return found


def finding(file: str, capability: Capability, source: str | None) -> Finding:
    line = capability.operation
    preview = approval_preview(file, source, line) if capability.preview else None
    return Finding(
        "AGT005", file, line, "Registered outbound send",
        "No recognized independent approval check precedes this send.",
        "Require a trusted one-time approval for the exact recipient and body.",
        confidence="medium", suggested_fix=preview,
    )
