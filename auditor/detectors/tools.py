import ast
from dataclasses import dataclass, replace

from ..finding import Finding, Step
from ..fixes.generator import approval_preview, operation_preview
from .operations import Parameters, Risk
from .resolution import DELETE_APIS, REPLACE_API


SEND = Risk(
    "AGT005", "Outbound send",
    "No recognized independent approval check precedes this send.",
    "Require a trusted one-time approval for the exact recipient and body.",
)
DELETE = Risk(
    "AGT005", "File or directory deletion",
    "No recognized independent approval check covers this deletion.",
    "Require a trusted one-time approval for the exact deletion operation and path.",
)
REPLACE = Risk(
    "AGT005", "File or directory replacement",
    "No recognized independent approval check covers this replacement.",
    "Require a trusted one-time approval for the exact source and destination paths.",
)
FILESYSTEM_APPROVALS = {**dict.fromkeys(DELETE_APIS, (DELETE, ("path",))), REPLACE_API: (REPLACE, ("src", "dst"))}


@dataclass(frozen=True)
class Capability:
    tool: str
    registration: int
    operation: int
    risk: Risk
    inputs: tuple[int, ...] = ()
    approval_line: int | None = None
    preview: bool = False
    via: tuple[tuple[str | None, int, str], ...] = ()
    file: str | None = None
    registration_file: str | None = None
    sources: tuple[Step, ...] = ()

    @property
    def guarded(self):
        return self.approval_line is not None


def approved(fn, body, call, api, store):
    """Recognize a fail-closed check covering the operation and its exact operands."""
    if api in FILESYSTEM_APPROVALS:
        _, parameters = FILESYSTEM_APPROVALS[api]
        remaining = parameters[len(call.args):]
        keywords = {kw.arg: kw.value for kw in call.keywords}
        if (len(call.args) > len(parameters) or len(keywords) != len(call.keywords)
                or keywords.keys() != set(remaining)):
            return False
        expected = [ast.Constant(api), *call.args, *(keywords[key] for key in remaining)]
    elif api in {"outbox.send", "mailer.send"} and len(call.args) == 2 and not call.keywords:
        expected = call.args
    else:
        return False
    if not all(isinstance(arg, (ast.Name, ast.Constant)) for arg in expected):
        return False
    # The approval store must come from outside the tool's own argument list.
    if any((isinstance(n, ast.arg) and n.arg == store)
           or (isinstance(n, ast.Name) and n.id == store and isinstance(n.ctx, ast.Store))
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
    return (isinstance(check, ast.Call) and ast.unparse(check.func) == f"{store}.consume"
            and not check.keywords and len(check.args) == len(expected)
            and all(ast.dump(a) == ast.dump(b) for a, b in zip(check.args, expected)))


def inspect_tool(fn, registration: int, has_store: bool, scope, warn,
                 local: set[str], *, file=None, registration_file=None,
                 context_first=False, methods=None) -> list[Capability]:
    """Match parameter-sensitive operations and independently check privileged actions."""
    found = []
    parameters = Parameters(fn, scope, warn, local, context_first=context_first, methods=methods)
    parameters.run()
    args = {arg.arg for arg in fn.args.args + fn.args.kwonlyargs + fn.args.posonlyargs}
    for owner, call, api, via, owner_scope in parameters.approval_calls:
        operation_file = owner_scope.file
        risk = FILESYSTEM_APPROVALS[api][0] if api in FILESYSTEM_APPROVALS else SEND
        body = owner.body[int(ast.get_docstring(owner) is not None):]
        index = next((i for i, stmt in enumerate(body) if isinstance(stmt, (ast.Expr, ast.Return))
                      and stmt.value is call), None)
        if index is None and api in {"outbox.send", "mailer.send"}:
            warn(call, "unsupported nested send operation", operation_file)
            continue
        demo_shape = (
            not via and has_store and args == {"recipient", "body"}
            and ast.unparse(call) == "outbox.send(recipient, body)"
            and not fn.args.vararg and not fn.args.kwarg
        )
        approval_line = None
        if index == 1:
            project = owner_scope.project
            trusted = project.trusted_stores if project else set()
            stores = {"approvals", *(name for name in trusted if "." not in name)}
            stores.update(alias for alias, name in owner_scope.aliases.items() if name in trusted)
            for store in sorted(stores):
                if not approved(owner, body, call, api, store):
                    continue
                imported = owner_scope.imports.get(store)
                local_store = (imported and project and imported.module in project.by_name) or any(
                    isinstance(n, ast.Name) and n.id == store and isinstance(n.ctx, ast.Store)
                    or isinstance(n, ast.ClassDef) and n.name == store
                    for n in ast.walk(owner_scope.module.tree))
                identifier = owner_scope.aliases.get(store, store)
                explicit = identifier in trusted or (not imported and store in trusted)
                if local_store and not explicit:
                    risk = replace(risk, explanation="Project-defined approval store requires independent review.")
                else:
                    approval_line = body[0].lineno
                    if risk == SEND and not explicit:
                        risk = replace(risk, severity="low", label="Guarded outbound send",
                                       explanation="The guard assumes a trusted single-use approval store.")
                break
        found.append(Capability(fn.name, registration, call.lineno, risk,
                                approval_line=approval_line, preview=demo_shape and index == 0, via=via,
                                file=operation_file or file, registration_file=registration_file))
    for line, risk, inputs, sources, via, operation_file in parameters.matches:
        found.append(Capability(fn.name, registration, line, risk, inputs, via=via,
                                file=operation_file or file, registration_file=registration_file, sources=sources))
    return found


def standalone_findings(cls, scope, warn, local):
    methods = scope.instance_methods(cls, warn)
    for fn in cls.body:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or fn.name not in {"_run", "_arun"}:
            continue
        if fn.decorator_list or not (fn.args.posonlyargs or fn.args.args):
            warn(fn, "unsupported standalone tool method")
            continue
        for cap in inspect_tool(fn, cls.lineno, False, scope, warn, local,
                                file=scope.file, context_first=True, methods=methods):
            if not cap.guarded or cap.risk.severity == "low":
                yield finding(scope.file, cap, None, fn, scope.aliases, standalone=cls)


def finding(file: str, capability: Capability, source: str | None, fn, aliases, *, standalone=None,
            unregistered=False) -> Finding:
    line = capability.operation
    risk = capability.risk
    if standalone or unregistered or capability.via or capability.sources:
        preview = None
    elif risk == SEND:
        preview = approval_preview(file, source, line) if capability.preview else None
    elif risk.rule == "AGT005":
        preview = None
    else:
        preview = operation_preview(file, source, line, risk.rule, fn, aliases)
    trace = capability.sources + tuple(Step("parameter", file, n, f"Tool input to {capability.tool}")
                                       for n in capability.inputs)
    trace += tuple(Step("helper", via_file or file, n, f"Call to {name}")
                   for via_file, n, name in capability.via)
    evidence = f"Registered tool: {risk.label}"
    explanation = ("A URL supplied by an external search result reaches the request destination."
                   if capability.sources else risk.explanation)
    if standalone:
        method = f"{standalone.name}.{fn.name}"
        evidence = f"Standalone tool {method}: {risk.label}"
        explanation = f"{explanation} Agent registration is unconfirmed."
        trace = (Step("tool_definition", file, fn.lineno, method),) + trace
    elif unregistered:
        evidence = f"Unregistered tool {fn.name}: {risk.label}"
        explanation = f"{explanation} Agent registration is unconfirmed."
        trace = (Step("tool_definition", file, fn.lineno, fn.name),) + trace
    if trace:
        trace += (Step("operation", capability.file or file, line, risk.label),)
    return Finding(
        risk.rule, capability.file or file, line, evidence,
        explanation, risk.guidance, severity=risk.severity,
        confidence="medium", trace=trace, suggested_fix=preview,
    )
