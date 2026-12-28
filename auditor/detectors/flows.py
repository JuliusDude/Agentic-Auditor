import ast
from dataclasses import dataclass, replace

from ..finding import Finding, Step
from .operations import imports as python_imports
from .resolution import EMAIL_PARSER, GITHUB_REPOSITORY, MAX_DEPTH, RETRIEVER
from .resolution import alias_for, bind, client_arguments, qualified, unpack
from .tools import Capability


RETRIEVED_DOCUMENTS = "Retrieved document content"
HTTP_CONTENT = "External page text"
EMAIL_CONTENT = "Parsed email content"
UPLOADED_CONTENT = "Uploaded file content"
URLOPEN = "urllib.request.urlopen"
EMAIL_INPUTS = {
    "email.message_from_bytes": "s",
    "email.message_from_string": "s",
    f"{EMAIL_PARSER}.parsebytes": "text",
    f"{EMAIL_PARSER}.parsestr": "text",
}
# Text conversions that keep the converted document's content.
CONVERTERS = {"markdownify.markdownify", "markdownify.MarkdownConverter.convert", "html2text.html2text"}
# Mutations that add an argument's content to a list in a tool result.
LIST_ADDS = {"append", "extend", "insert"}
GITHUB_CONTENT = {
    f"{GITHUB_REPOSITORY}.get_issue": "GitHub issue content",
    f"{GITHUB_REPOSITORY}.get_pull": "GitHub pull request content",
}


@dataclass(frozen=True)
class Origin:
    line: int
    message: int | None = None
    via: tuple[tuple[str | None, int, str], ...] = ()
    file: str | None = None
    message_file: str | None = None
    label: str = HTTP_CONTENT
    source_object: bool = False

    @property
    def is_content(self):
        return self.label != UPLOADED_CONTENT or not self.source_object


class Sources:
    """Trace message input through expressions and bounded helper returns."""

    def __init__(self, scope, warn, budget=None):
        self.scope = scope
        self.warn = warn
        self.budget = budget if budget is not None else [64]
        # Loops in a traced return path that could not be modelled.
        self.unsupported_loops = []

    def origins(self, expr, bindings=None, aliases=None, depth=0, imports=None) -> set[Origin]:
        bindings = self.scope.origins if bindings is None else bindings
        aliases = self.scope.aliases if aliases is None else aliases
        imports = self.scope.imports if imports is None else imports

        def trace(child):
            return self.origins(child, bindings, aliases, depth, imports)

        if isinstance(expr, ast.Name):
            return bindings.get(expr.id, set())
        if (isinstance(expr, ast.Await) and isinstance(expr.value, ast.Call)
                and qualified(expr.value.func, aliases) == f"{RETRIEVER}.ainvoke"):
            return {Origin(expr.value.lineno, file=self.scope.file, label=RETRIEVED_DOCUMENTS)}
        if isinstance(expr, ast.Call):
            callee = qualified(expr.func, aliases)
            if callee in {"requests.get", "httpx.get", URLOPEN}:
                return {Origin(expr.lineno, file=self.scope.file, source_object=True)}
            if callee == "bs4.BeautifulSoup":
                # Parsed markup keeps the source of the document it was built from.
                markup = expr.args[0] if expr.args else next(
                    (kw.value for kw in expr.keywords if kw.arg == "markup"), None)
                return trace(markup) if markup is not None else set()
            if callee in CONVERTERS and len(expr.args) == 1 and not expr.keywords:
                return trace(expr.args[0])
            if callee == f"{RETRIEVER}.invoke":
                return {Origin(expr.lineno, file=self.scope.file, label=RETRIEVED_DOCUMENTS)}
            if callee in GITHUB_CONTENT:
                return {Origin(expr.lineno, file=self.scope.file, label=GITHUB_CONTENT[callee])}
            if callee == "streamlit.file_uploader":
                return {Origin(expr.lineno, file=self.scope.file, label=UPLOADED_CONTENT, source_object=True)}
            if callee in EMAIL_INPUTS:
                raw = expr.args[0] if expr.args else next(
                    (kw.value for kw in expr.keywords if kw.arg == EMAIL_INPUTS[callee]), None)
                if raw is not None and not isinstance(raw, (ast.Constant, ast.Starred)):
                    return {Origin(expr.lineno, file=self.scope.file, label=EMAIL_CONTENT, source_object=True)}
            if isinstance(expr.func, ast.Attribute):
                method = expr.func.attr
                if (method in {"get_body", "get_content", "get_payload"}
                        or (method == "get" and expr.args and is_subject(expr.args[0]))):
                    return {replace(origin, source_object=method == "get_body")
                            for origin in trace(expr.func.value)
                            if origin.label == EMAIL_CONTENT and origin.source_object}
                if method in {"read", "getvalue", "decode"}:
                    origins = trace(expr.func.value)
                    uploaded = {replace(origin, source_object=False) for origin in origins
                                if origin.label == UPLOADED_CONTENT
                                and origin.source_object == (method != "decode")}
                    # A response body read from urlopen, or decoded page bytes.
                    page = {replace(origin, source_object=False) for origin in origins
                            if origin.label == HTTP_CONTENT and method in {"read", "decode"}}
                    return uploaded | page
                if method == "get_text":
                    return trace(expr.func.value)
                if expr.func.attr == "format":
                    parts = [expr.func.value, *expr.args, *(kw.value for kw in expr.keywords)]
                    return set().union(*(trace(part) for part in parts))
                if expr.func.attr == "json":
                    return {replace(origin, source_object=False) if origin.label == HTTP_CONTENT else origin
                            for origin in trace(expr.func.value)}
                if expr.func.attr == "join" and is_separator(expr.func.value) and len(expr.args) == 1 and not expr.keywords:
                    return trace(expr.args[0])
            helper = self.scope.helper(expr.func, self.scope.functions, imports, self.warn)
            if helper is not None and not (isinstance(expr.func, ast.Name) and expr.func.id in bindings):
                scope, fn = helper
                args = [trace(arg) for arg in expr.args]
                kwargs = {kw.arg: trace(kw.value) for kw in expr.keywords}
                bound = bind(fn, args, kwargs)
                if bound is None or any(isinstance(a, ast.Starred) for a in expr.args):
                    if scope is not self.scope:
                        self.warn(expr, "unresolved imported helper arguments", self.scope.file)
                    return set()
                if depth >= MAX_DEPTH or not self.budget[0]:
                    self.warn(expr, "message helper analysis limit reached", self.scope.file)
                    return set()
                self.budget[0] -= 1
                clients = client_arguments(fn, expr, aliases)
                child = Sources(scope, self.warn, self.budget)
                child.unsupported_loops = self.unsupported_loops
                returned = child.helper(fn, bound, clients, depth + 1)
                step = (self.scope.file, expr.lineno, fn.name)
                return {replace(o, via=o.via + (step,)) for o in returned}
        if isinstance(expr, ast.Dict):
            result = set()
            for key, value in zip(expr.keys, expr.values):
                if isinstance(key, ast.Constant) and key.value in ("messages", "content"):
                    for origin in trace(value):
                        if key.value == "content":
                            origin = replace(origin, message=expr.lineno, message_file=self.scope.file)
                        result.add(origin)
            return result
        if isinstance(expr, ast.Attribute) and expr.attr in {"text", "content"}:
            return {replace(origin, source_object=False) if origin.label == HTTP_CONTENT else origin
                    for origin in trace(expr.value)}
        if isinstance(expr, ast.Attribute) and expr.attr in {"title", "body"}:
            return {origin for origin in trace(expr.value) if origin.label in GITHUB_CONTENT.values()}
        if isinstance(expr, ast.Attribute) and expr.attr == "page_content":
            return {origin for origin in trace(expr.value) if origin.label == RETRIEVED_DOCUMENTS}
        if isinstance(expr, (ast.GeneratorExp, ast.ListComp)) and len(expr.generators) == 1:
            generator = expr.generators[0]
            if isinstance(generator.target, ast.Name):
                name = generator.target.id
                local = {**bindings, name: trace(generator.iter)}
                local_aliases = {k: v for k, v in aliases.items() if k != name}
                local_imports = {k: v for k, v in imports.items() if k != name}
                return self.origins(expr.elt, local, local_aliases, depth, local_imports)
        if isinstance(expr, ast.Subscript):
            result = set()
            for origin in trace(expr.value):
                if origin.label == EMAIL_CONTENT and origin.source_object:
                    if is_subject(expr.slice):
                        result.add(replace(origin, source_object=False))
                else:
                    result.add(origin)
            return result
        if isinstance(expr, ast.Await):
            return trace(expr.value)
        if isinstance(expr, (ast.JoinedStr, ast.FormattedValue, ast.List, ast.Tuple, ast.BinOp)):
            return set().union(*(trace(child) for child in ast.iter_child_nodes(expr)))
        return set()

    def helper(self, fn, bound, clients, depth):
        aliases = self.scope.aliases.copy()
        imports = self.scope.imports.copy()
        for name in bound:
            aliases.pop(name, None)
            imports.pop(name, None)
        aliases.update(clients)
        origins, _ = self.returned(fn.body, bound, aliases, depth, imports)
        return origins

    def tool_result(self, fn):
        """Trace values returned by the registered function in its defining scope."""
        args = fn.args
        params = {arg.arg for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs,
                                     args.vararg, args.kwarg] if arg is not None}
        aliases = {name: value for name, value in self.scope.aliases.items() if name not in params}
        imports = {name: value for name, value in self.scope.imports.items() if name not in params}
        return self.returned(fn.body, {}, aliases, 0, imports)

    def returned(self, body, bound, aliases, depth, imports):
        for stmt in body:
            if isinstance(stmt, ast.Return):
                return self.origins(stmt.value, bound, aliases, depth, imports), stmt.lineno
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                aliases.update(python_imports(stmt))
                if self.scope.module is not None:
                    imports.update(self.scope.module.imports(stmt))
            elif isinstance(stmt, (ast.With, ast.AsyncWith)) and len(stmt.items) == 1:
                item = stmt.items[0]
                client = alias_for(item.context_expr, aliases)
                if not isinstance(item.optional_vars, ast.Name):
                    return set(), None
                name = item.optional_vars.id
                if is_page_opener(item.context_expr, aliases):
                    bound[name] = self.origins(item.context_expr, bound, aliases, depth, imports)
                    aliases.pop(name, None)
                    imports.pop(name, None)
                elif client in {"requests", "httpx"}:
                    aliases[name] = client
                else:
                    return set(), None
                if stmt.body and isinstance(stmt.body[-1], ast.Return):
                    return self.returned(stmt.body, bound, aliases, depth, imports)
                self.returned(stmt.body, bound, aliases, depth, imports)
            elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                if len(targets) == 1 and isinstance(targets[0], (ast.List, ast.Tuple)):
                    pairs = [(item, self.origins(expr, bound, aliases, depth, imports))
                             for item, expr in unpack(targets[0], stmt.value)]
                    for item, origins in pairs:
                        if isinstance(item, ast.Name):
                            bound[item.id] = origins
                            aliases.pop(item.id, None)
                            imports.pop(item.id, None)
                        elif origins:
                            self.warn(item, "unsupported helper content assignment", self.scope.file)
                    continue
                if len(targets) != 1 or not isinstance(targets[0], ast.Name):
                    return set(), None
                name = targets[0].id
                bound[name] = self.origins(stmt.value, bound, aliases, depth, imports)
                alias = alias_for(stmt.value, aliases)
                aliases.pop(name, None)
                imports.pop(name, None)
                if alias:
                    aliases[name] = alias
            elif isinstance(stmt, ast.While):
                self.unsupported_loops.append(stmt)
                return set(), None
            elif isinstance(stmt, (ast.For, ast.AsyncFor)):
                if not self.loop(stmt, bound, aliases, depth, imports):
                    self.unsupported_loops.append(stmt)
                    return set(), None
            elif isinstance(stmt, ast.Try):
                return self.attempt(stmt, bound, aliases, depth, imports)
            elif isinstance(stmt, ast.Expr):
                self.mutation(stmt.value, bound, aliases, depth, imports)
            else:
                return set(), None
        return set(), None

    def mutation(self, expr, bound, aliases, depth, imports):
        """Add appended content to a bound list, such as `parts.append(text)`."""
        if (isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute)
                and expr.func.attr in LIST_ADDS and isinstance(expr.func.value, ast.Name)
                and expr.func.value.id in bound and not expr.keywords):
            added = set().union(*(self.origins(arg, bound, aliases, depth, imports) for arg in expr.args))
            bound[expr.func.value.id] = bound[expr.func.value.id] | added

    def loop(self, stmt, bound, aliases, depth, imports):
        """Accumulate a for loop that only assigns, mutates lists or calls.

        The body may run any number of times, so names keep the union of their
        values before and after each pass. Two passes carry a value from one
        iteration into the next statement that reads it.
        """
        if stmt.orelse or not isinstance(stmt.target, (ast.Name, ast.Tuple, ast.List)):
            return False
        allowed = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr)
        if not all(isinstance(child, allowed) for child in stmt.body):
            return False
        items = self.origins(stmt.iter, bound, aliases, depth, imports)
        targets = [stmt.target] if isinstance(stmt.target, ast.Name) else list(stmt.target.elts)
        if not all(isinstance(target, ast.Name) for target in targets):
            return False
        loop_names = {target.id for target in targets}
        for child in stmt.body:
            if isinstance(child, ast.Expr):
                continue
            if isinstance(child, ast.AnnAssign) and child.value is None:
                return False
            nodes = child.targets if isinstance(child, ast.Assign) else [child.target]
            if len(nodes) != 1 or not isinstance(nodes[0], ast.Name):
                return False
            loop_names.add(nodes[0].id)
        for name in loop_names:
            aliases.pop(name, None)
            imports.pop(name, None)
        for target in targets:
            bound[target.id] = bound.get(target.id, set()) | items
        for _ in range(2):
            for child in stmt.body:
                if isinstance(child, ast.Expr):
                    self.mutation(child.value, bound, aliases, depth, imports)
                    continue
                name = (child.targets[0] if isinstance(child, ast.Assign) else child.target).id
                value = self.origins(child.value, bound, aliases, depth, imports)
                if isinstance(child, ast.AugAssign):
                    value |= bound.get(name, set())
                bound[name] = bound.get(name, set()) | value
        return True

    def attempt(self, stmt, bound, aliases, depth, imports):
        """Return the union of a try body and its handlers when each ends in a return."""
        branches = [stmt.body, *(handler.body for handler in stmt.handlers)]
        if stmt.orelse or stmt.finalbody or not all(branch and isinstance(branch[-1], ast.Return)
                                                    for branch in branches):
            return set(), None
        origins, line = self.returned(stmt.body, bound, aliases, depth, imports)
        if line is None:
            return set(), None
        for handler in stmt.handlers:
            local = dict(bound)
            if handler.name:
                local[handler.name] = set()
            handled, _ = self.returned(handler.body, local, dict(aliases), depth, dict(imports))
            origins |= handled
        return origins, line


def is_separator(expr):
    """A literal string or `chr(n)` used as the separator in `sep.join(parts)`."""
    if isinstance(expr, ast.Constant):
        return isinstance(expr.value, str)
    return (isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id == "chr"
            and len(expr.args) == 1 and isinstance(expr.args[0], ast.Constant) and not expr.keywords)


def is_page_opener(expr, aliases):
    """A urlopen call used as a context manager yields the response object."""
    return isinstance(expr, ast.Call) and qualified(expr.func, aliases) == URLOPEN


def is_subject(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.lower() == "subject"


def source_trace(file, origin):
    return (
        Step("source", origin.file or file, origin.line, origin.label),
        *(Step("helper", via_file or file, line, f"Return from {name}")
          for via_file, line, name in origin.via),
    )


def finding(file: str, origin: Origin, invocation: int, agent: str, cap: Capability) -> Finding:
    trace = source_trace(file, origin) + (
        Step("message", origin.message_file or file, origin.message or invocation, "Message content"),
        Step("invoke", file, invocation, f"Input to {agent}"),
    )
    return linked_finding(file, invocation, agent, cap, trace)


def result_finding(file, line, origin, agent, producer, cap):
    trace = source_trace(file, origin) + (
        Step("tool_result", file, line, f"Return from {producer} to {agent}"),
    )
    return linked_finding(file, line, agent, cap, trace)


def linked_finding(file, line, agent, cap, trace):
    is_result = trace[-1].kind == "tool_result"
    trace += (
        Step("registration", cap.registration_file or file, cap.registration, f"{agent} has {cap.tool}"),
        *(Step("helper", via_file or file, line, f"Call to {name}")
          for via_file, line, name in cap.via),
    )
    if cap.approval_line is not None:
        trace += (Step("approval", cap.file or file, cap.approval_line, "Recognized approval guard"),)
    trace += (Step("operation", cap.file or file, cap.operation, cap.risk.label),)
    note = ("A recognized approval guard restricts this action." if cap.guarded
            else f"Review the operation in {cap.risk.rule}.")
    return Finding(
        "AGT006", file, line, ("External tool result reaches a tool-enabled agent" if is_result
                               else "External content reaches a tool-enabled agent"),
        f"Available capability: {cap.risk.label}. {note}",
        "Remove unnecessary tools or enforce authorization outside the model.",
        severity="medium" if cap.guarded else cap.risk.severity, confidence="medium", trace=trace,
    )
