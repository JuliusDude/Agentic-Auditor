"""Track model-visible arguments to sensitive operations inside a registered tool."""

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
import re

from ..finding import Step
from .resolution import APPROVAL_APIS, MAX_DEPTH, TAVILY, alias_for, bind, client_arguments, qualified, unpack
from .local_methods import local_transforms


@dataclass(frozen=True)
class Risk:
    rule: str
    label: str
    explanation: str
    guidance: str
    severity: str = "high"


COMMAND = Risk(
    "AGT001", "Command or code execution",
    "A tool argument can influence command text, the executable or evaluated code.",
    "Prefer a library API. Otherwise fix the executable, disable the shell and validate arguments.",
)
DESERIALIZE = Risk(
    "AGT001", "Unsafe pickle deserialization",
    "Tool input reaches a deserializer capable of executing code.",
    "Use a data-only format such as JSON and validate its schema.",
)
YAML_LOAD = Risk(
    "AGT001", "Unsafe YAML deserialization",
    "Tool input reaches a YAML loader that can construct arbitrary Python objects.",
    "Use yaml.safe_load or pass Loader=yaml.SafeLoader and validate the schema.",
)
SQL = Risk(
    "AGT002", "Dynamic SQL statement",
    "A tool argument reaches the SQL statement itself.",
    "Keep the statement constant, bind values through the driver and allowlist identifiers.",
)
READ = Risk(
    "AGT003", "File read",
    "A tool argument influences the path opened for reading.",
    "Map approved resource names to fixed paths and enforce read permissions.", "medium",
)
WRITE = Risk(
    "AGT003", "File write",
    "A tool argument influences the path of a potentially writable file.",
    "Restrict writes to an approved set of destinations outside model control.",
)
HTTP = Risk(
    "AGT004", "HTTP request destination",
    "A tool argument reaches the request URL.",
    "Use trusted destinations, pass data separately and review redirects and network policy.",
)


@dataclass(frozen=True)
class Value:
    # Retain parameter locations instead of source text in evidence.
    inputs: frozenset[int] = frozenset()
    literal: str | bool | None = None
    program: "Value | None" = None
    fixed_map: bool = False
    checked_path: bool = False
    encoded: bool = False
    fixed_url: bool = False
    external: frozenset[Step] = frozenset()
    search: tuple[str, Step] | None = None


UNKNOWN = Value()


def combine(values: Iterable[Value]) -> Value:
    values = tuple(values)
    return Value(frozenset().union(*(v.inputs for v in values)),
                 external=frozenset().union(*(v.external for v in values)))


def search_field(value: Value, key: Value) -> Value | None:
    if value.search is None:
        return None
    part, source = value.search
    if part == "response" and key.literal == "results":
        return Value(search=("results", source))
    if part == "result" and key.literal == "url":
        return Value(external=frozenset({source}))
    return UNKNOWN


def fixed_map(node: ast.AST) -> bool:
    return (isinstance(node, ast.Dict) and all(k is not None for k in node.keys)
            and all(isinstance(v, ast.Constant) and isinstance(v.value, str) for v in node.values))


def imports(node: ast.AST) -> Iterator[tuple[str, str]]:
    if isinstance(node, ast.Import):
        for alias in node.names:
            root = alias.name.split(".")[0]
            yield alias.asname or root, alias.name if alias.asname else root
    elif isinstance(node, ast.ImportFrom) and node.module:
        for alias in node.names:
            yield alias.asname or alias.name, f"{node.module}.{alias.name}"


def path_check(test):
    if (isinstance(test, ast.Compare) and len(test.ops) == 1
            and isinstance(test.left, ast.Name) and isinstance(test.ops[0], (ast.In, ast.NotIn))
            and isinstance(test.comparators[0], (ast.Tuple, ast.List, ast.Set))
            and test.comparators[0].elts and all(
                isinstance(v, ast.Constant) and isinstance(v.value, str) and v.value
                for v in test.comparators[0].elts)):
        return test.left.id, isinstance(test.ops[0], ast.In)
    return None, False


def query_prefix(text):
    # No interpolation in the scheme, authority or path. Require the first
    # substitution to start at a query boundary or after a fixed field name.
    return isinstance(text, str) and bool(re.fullmatch(
        r"https?://[A-Za-z0-9.-]+(?::\d+)?(?:/[A-Za-z0-9._~/-]*)?\?(?:[\w.-]+=)?", text))


def injected(annotation: ast.expr | None, aliases: dict[str, str]) -> bool:
    if annotation is None:
        return False
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            annotation = ast.parse(annotation.value, mode="eval").body
        except SyntaxError:
            return False
    markers = {"ToolRuntime", "InjectedToolArg", "InjectedToolCallId",
               "InjectedState", "InjectedStore", "RunnableConfig"}
    return any(qualified(node, aliases).split(".")[-1] in markers
               for node in ast.walk(annotation) if isinstance(node, (ast.Name, ast.Attribute)))


PROCESS = {f"subprocess.{name}" for name in (
    "run", "Popen", "call", "check_call", "check_output",
)}
SHELL = {"os.system", "os.popen", "subprocess.getoutput", "subprocess.getstatusoutput"}
UNSAFE_YAML = {"yaml.unsafe_load", "yaml.unsafe_load_all", "yaml.full_load", "yaml.full_load_all"}
SAFE_YAML_LOADERS = {"yaml.SafeLoader", "yaml.CSafeLoader", "yaml.BaseLoader", "yaml.CBaseLoader"}
SPAWN = {f"os.spawn{suffix}" for suffix in ("l", "le", "lp", "lpe", "v", "ve", "vp", "vpe")}
ASYNC_SHELL = {"asyncio.create_subprocess_shell", "asyncio.subprocess.create_subprocess_shell"}
CLIENTS = {"aiohttp", "requests", "requests.api", "httpx"}
METHODS = {"get", "post", "put", "delete", "patch", "head", "options", "request", "stream"}
INTERPRETERS = {"sh", "bash", "zsh", "cmd", "powershell", "pwsh", "python", "python3"}
# Case-sensitive flags whose next argument is evaluated source code.
EVAL_FLAGS = {name: {"-e", "--eval", "-p", "--print"} for name in ("node", "nodejs")}


def classify(name: str, receiver: Value, args: list[Value],
             kwargs: dict[str | None, Value]) -> tuple[Risk, Value] | None:
    """Select only the sensitive operand. Ignore bound SQL values, bodies and headers."""
    def argument(index, *keys):
        if index < len(args):
            return args[index]
        return next((kwargs[k] for k in keys if k in kwargs), UNKNOWN)

    module, _, method = name.rpartition(".")
    if name in {"pickle.loads", "pickle.load"}:
        return DESERIALIZE, argument(0, "data", "file")
    if name in UNSAFE_YAML:
        return YAML_LOAD, argument(0, "stream")
    if name in {"yaml.load", "yaml.load_all"}:
        # Only a recognized safe loader clears the call. A missing loader is
        # unsafe before PyYAML 5.1 and an error from 6.0.
        if argument(1, "Loader").literal in SAFE_YAML_LOADERS:
            return None
        return YAML_LOAD, argument(0, "stream")
    if name in {"os.execv", "os.execve", "os.execvp", "os.execvpe"}:
        return COMMAND, argument(0, "path", "file")
    if name in SPAWN:
        # The first argument is the wait mode. The executable follows it.
        return COMMAND, argument(1, "path", "file")
    if name == "os.rename":
        # Either operand selects a file that is moved or overwritten.
        operands = (argument(0, "src"), argument(1, "dst"))
        return WRITE, combine(value for value in operands if not value.checked_path)
    if name in {"os.makedirs", "os.mkdir"}:
        return WRITE, argument(0, "name", "path")
    if name in {"shutil.copy", "shutil.copy2", "shutil.copyfile"}:
        src, dst = argument(0, "src"), argument(1, "dst")
        return (WRITE, dst) if dst.inputs and not dst.checked_path else (READ, src)
    if name == "@tool.process.run":
        return COMMAND, argument(0, "commands", "command")
    if name in {"@tool.db.run_no_throw", "@tool.db.run"}:
        return SQL, argument(0, "command", "query")
    if module == "@tool.requests_wrapper" and method.removeprefix("a") in METHODS:
        return HTTP, argument(int(method.removeprefix("a") in {"request", "stream"}), "url")
    if name in SHELL | ASYNC_SHELL or name in {"eval", "exec", "builtins.eval", "builtins.exec"}:
        return COMMAND, argument(0, "command", "cmd", "source")
    if name in PROCESS:
        argv = argument(0, "args")
        shell = kwargs.get("shell", Value(literal=False))
        program = argv.program if argv.program is not None and shell.literal is False else argv
        return COMMAND, combine([program, kwargs.get("executable", UNKNOWN)])
    if method in {"execute", "executemany", "executescript"} and "." in name:
        return SQL, argument(0, "sql", "query", "statement", "operation", "sql_script")
    if method == "open":
        builtin = name in {"open", "builtins.open", "io.open"}
        if name == "os.open":
            risk = READ if argument(1, "flags").literal == "os.O_RDONLY" else WRITE
            return risk, argument(0, "path")
        path = argument(0, "file") if builtin else receiver
        index = int(builtin)
        mode = argument(index, "mode").literal if len(args) > index or "mode" in kwargs else "r"
        read = isinstance(mode, str) and not any(flag in mode for flag in "wax+")
        return READ if read else WRITE, path
    if method in {"read_text", "read_bytes", "write_text", "write_bytes"}:
        return READ if method.startswith("read") else WRITE, receiver
    # Path.unlink deletes its receiver. os.unlink is a deletion API under AGT005.
    if method == "unlink" and module != "os":
        return WRITE, receiver
    if module in CLIENTS and method in METHODS:
        return HTTP, argument(int(method in {"request", "stream"}), "url")
    if name in {"urllib.request.urlopen", "urllib.request.urlretrieve"}:
        return HTTP, argument(0, "url")
    return None


# Each nested loop doubles the passes over its body; deeper nesting gets one pass and a diagnostic.
MAX_LOOP_DEPTH = 4
# Silent passes allowed for loop-carried values to settle.
MAX_LOOP_PASSES = 8


class Parameters(ast.NodeVisitor):
    """Forward propagation with isolated bindings for each helper call."""

    def __init__(self, fn, scope, warn, local, *, bound=None, via=(), budget=None,
                 context_first=False, methods=None):
        self.fn = fn
        self.methods = methods
        self.scope = scope
        self.aliases = scope.aliases.copy()
        self.helpers = scope.functions.copy()
        self.imports = scope.imports.copy()
        self.via = via
        self.budget = budget if budget is not None else [64]
        self.warn = warn
        self.local = local
        self.values = {name: Value(fixed_map=True) for name in scope.fixed_maps}
        self.matches = []
        self.approval_calls = []
        self.returns = []
        self.loop_depth = 0
        args = fn.args
        positional = args.posonlyargs + args.args
        context = positional[0] if context_first and positional else None
        for param in [*positional, *args.kwonlyargs, args.vararg, args.kwarg]:
            if param:
                self.aliases.pop(param.arg, None)
                self.helpers.pop(param.arg, None)
                self.imports.pop(param.arg, None)
                if bound is not None:
                    self.values[param.arg] = bound[param.arg]
                else:
                    internal = param is context or injected(param.annotation, scope.aliases)
                    if methods is not None and param.arg == "run_manager":
                        internal = True
                    self.values[param.arg] = UNKNOWN if internal else Value(frozenset({param.lineno}))
        if methods is not None and positional:
            self.aliases[positional[0].arg] = "@tool"

    def run(self):
        for statement in self.fn.body:
            self.visit(statement)
            if isinstance(statement, (ast.Return, ast.Raise)):
                break
        return self.returns[0] if len(self.returns) == 1 else combine(self.returns)

    def visit_Return(self, node):
        value = self.visit(node.value) if node.value else UNKNOWN
        self.returns.append(value)
        return value

    def visit_JoinedStr(self, node):
        parts = [self.visit(v) for v in node.values]
        fixed = bool(parts and query_prefix(parts[0].literal))
        for expr, value in zip(node.values, parts):
            if isinstance(expr, ast.FormattedValue):
                fixed &= value.encoded and expr.conversion == -1 and expr.format_spec is None
        return replace(combine(parts), fixed_url=fixed)

    def visit_FormattedValue(self, node):
        value = self.visit(node.value)
        return combine([value, self.visit(node.format_spec)]) if node.format_spec else value

    def visit_BinOp(self, node):
        left, right = self.visit(node.left), self.visit(node.right)
        fixed = isinstance(node.op, ast.Add) and query_prefix(left.literal) and right.encoded
        return replace(combine([left, right]), fixed_url=fixed)

    def generic_visit(self, node):
        return combine(self.visit(child) for child in ast.iter_child_nodes(node))

    def visit_Constant(self, node):
        return Value(literal=node.value) if isinstance(node.value, (str, bool)) else UNKNOWN

    def visit_Name(self, node):
        if node.id not in self.values and self.aliases.get(node.id) in SAFE_YAML_LOADERS:
            return Value(literal=self.aliases[node.id])
        return self.values.get(node.id, UNKNOWN)

    def visit_Attribute(self, node):
        name = qualified(node, self.aliases)
        if name == "os.O_RDONLY" or name in SAFE_YAML_LOADERS:
            return Value(literal=name)
        return self.visit(node.value)

    def visit_List(self, node):
        values = [self.visit(item) for item in node.elts]
        if not values:
            return UNKNOWN
        program = values[0]
        # A fixed interpreter may still receive model-controlled code as an argument.
        if len(values) >= 3 and isinstance(program.literal, str):
            executable = program.literal.replace("\\", "/").split("/")[-1].lower().removesuffix(".exe")
            flag = str(values[1].literal)
            combined = executable in {"bash", "sh", "zsh", "ksh", "dash"} and re.fullmatch(
                r"-[a-zA-Z]*c[a-zA-Z]*", flag)
            if (combined or (executable in INTERPRETERS and flag.lower() in {"/c", "-c", "-command"})
                    or flag in EVAL_FLAGS.get(executable, ())):
                program = combine([program, values[2]])
        return Value(combine(values).inputs, program=program)

    visit_Tuple = visit_List

    def visit_Dict(self, node):
        value = self.generic_visit(node)
        return Value(value.inputs, fixed_map=fixed_map(node))

    def visit_Subscript(self, node):
        base, key = self.visit(node.value), self.visit(node.slice)
        if base.search is not None and base.search[0] == "results" and isinstance(node.slice, ast.Constant):
            if type(node.slice.value) is int:
                return Value(search=("result", base.search[1]))
        field = search_field(base, key)
        if field is not None:
            return field
        return UNKNOWN if base.fixed_map else combine([base, key])

    def visit_Call(self, node):
        name = qualified(node.func, self.aliases)
        receiver = self.visit(node.func.value) if isinstance(node.func, ast.Attribute) else UNKNOWN
        args = [self.visit(arg) for arg in node.args]
        kwargs = {kw.arg: self.visit(kw.value) for kw in node.keywords}
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            method_name = node.func.attr
            if method_name in {"append", "extend", "insert", "update", "setdefault"}:
                added = args[1:] if method_name == "insert" else args
                self.values[node.func.value.id] = combine([receiver, *added, *kwargs.values()])
        if name == f"{TAVILY}.search":
            source = Step("source", self.scope.file, node.lineno, "Tavily search result URL")
            return Value(search=("response", source))
        if name.endswith(".get") and args and receiver.search is not None:
            return search_field(receiver, args[0])
        module, _, method_name = name.rpartition(".")
        offset = 2 if method_name == "request" else 1
        if method_name == "request":
            method_name = str((args[0] if args else kwargs.get("method", UNKNOWN)).literal).lower()
        body = [*args[offset:], *(kwargs[k] for k in ("data", "json", "content", "files", "body") if k in kwargs)]
        write = module in CLIENTS and method_name in {"post", "put", "patch"} and combine(body).inputs
        configured = self.scope.project and name in self.scope.project.send_functions
        if (name in APPROVAL_APIS and name not in self.local) or write or configured:
            self.approval_calls.append((self.fn, node, name, self.via, self.scope))
        method = (self.methods or {}).get(name)
        if name.startswith("@tool.deps.") and method is None:
            self.warn(node, "unresolved dependency method", self.scope.file)
        if method is not None:
            # Inherited methods from another module carry their defining scope.
            helper = method if isinstance(method, tuple) else (self.scope, method)
        else:
            helper = self.scope.helper(node.func, self.helpers, self.imports, self.warn)
        if helper is not None:
            scope, fn = helper
            arguments = [UNKNOWN, *args] if method is not None else args
            bound = bind(fn, arguments, kwargs, constant_defaults=self.visit_Constant)
            if bound is not None and not any(isinstance(a, ast.Starred) for a in node.args):
                if len(self.via) >= MAX_DEPTH or not self.budget[0]:
                    self.warn(node, "helper analysis limit reached", self.scope.file)
                    return combine([*args, *kwargs.values()])
                self.budget[0] -= 1
                local = self.local if scope is self.scope else set(local_transforms(scope.module.tree))
                child = Parameters(fn, scope, self.warn, local, bound=bound,
                                   via=self.via + ((self.scope.file, node.lineno, fn.name),),
                                   budget=self.budget, methods=self.methods if method is not None else None)
                if method is None:
                    child.aliases.update(client_arguments(fn, node, self.aliases))
                result = child.run()
                self.matches.extend(child.matches)
                self.approval_calls.extend(child.approval_calls)
                return result
            if method is not None:
                self.warn(node, "unresolved tool method arguments", self.scope.file)
            elif scope is not self.scope:
                self.warn(node, "unresolved imported helper arguments", self.scope.file)
        if name in {"urllib.parse.quote", "urllib.parse.quote_plus", "urllib.parse.urlencode"}:
            if len(args) == 1 and not kwargs:
                return replace(combine(args), encoded=True)
        if name in {"Path", "pathlib.Path"} and len(args) == 1 and not kwargs:
            return Value(args[0].inputs, checked_path=args[0].checked_path)
        match = None if name in self.local else classify(name, receiver, args, kwargs)
        if match:
            risk, operand = match
            if None in kwargs or any(isinstance(arg, ast.Starred) for arg in node.args):
                self.warn(node, f"unresolved argument unpacking for {risk.rule}", self.scope.file)
            restricted = ((risk in (READ, WRITE) and operand.checked_path) or (risk == HTTP and operand.fixed_url))
            external = operand.external if risk == HTTP else frozenset()
            if (operand.inputs or external) and not restricted:
                self.matches.append((node.lineno, risk, tuple(sorted(operand.inputs)), tuple(sorted(external)), self.via,
                                     self.scope.file))
            return UNKNOWN
        if name.endswith(".get") and receiver.fixed_map:
            return args[1] if len(args) > 1 else UNKNOWN
        if name == "urllib.request.Request":
            return args[0] if args else kwargs.get("url", UNKNOWN)
        return combine([receiver, *args, *kwargs.values()])

    def assign(self, name, expr, value):
        alias = alias_for(expr, self.aliases)
        self.aliases.pop(name, None)
        self.helpers.pop(name, None)
        self.imports.pop(name, None)
        if alias:
            self.aliases[name] = alias
        self.values[name] = value

    def visit_With(self, node):
        for item in node.items:
            value = self.visit(item.context_expr)
            if isinstance(item.optional_vars, ast.Name):
                self.assign(item.optional_vars.id, item.context_expr, value)
        for statement in node.body:
            self.visit(statement)
        return UNKNOWN

    visit_AsyncWith = visit_With

    def visit_For(self, node):
        iterable = self.visit(node.iter)
        values, aliases, imports, helpers = (self.values.copy(), self.aliases.copy(),
                                             self.imports.copy(), self.helpers.copy())
        def bind():
            # Every iteration starts by rebinding the loop target.
            if isinstance(node.target, ast.Name) and iterable.search is not None and iterable.search[0] == "results":
                self.assign(node.target.id, None, Value(search=("result", iterable.search[1])))
            else:
                self.bind_target(node.target, iterable)
        bind()
        self.loop_body(node.body, (values, aliases, imports, helpers), start=bind)
        for stmt in node.orelse:
            self.visit(stmt)
        return UNKNOWN

    visit_AsyncFor = visit_For

    def visit_While(self, node):
        self.visit(node.test)
        entry = (self.values.copy(), self.aliases.copy(), self.imports.copy(), self.helpers.copy())
        self.loop_body(node.body, entry, test=node.test)
        for stmt in node.orelse:
            self.visit(stmt)
        return UNKNOWN

    def merge_loop(self, entry):
        """Keep values that could hold on entry or after the body ran."""
        values, aliases, imports, helpers = entry
        for name in self.values.keys() | values.keys():
            before, after = values.get(name, UNKNOWN), self.values.get(name, UNKNOWN)
            self.values[name] = before if before == after else combine([before, after])
        self.aliases = {name: value for name, value in self.aliases.items() if aliases.get(name) == value}
        self.imports = {name: value for name, value in self.imports.items() if imports.get(name) == value}
        self.helpers = {name: value for name, value in self.helpers.items() if helpers.get(name) == value}

    def loop_body(self, body, entry, test=None, start=None):
        """Visit a loop body until values from one iteration reach the next.

        Loops nested deeper than MAX_LOOP_DEPTH get a single pass and a diagnostic.
        """
        if self.loop_depth >= MAX_LOOP_DEPTH:
            self.warn(body[0], "loop nesting limit reached", self.scope.file)
            for stmt in body:
                self.visit(stmt)
            self.merge_loop(entry)
            return
        self.loop_depth += 1
        try:
            self.two_passes(body, entry, test, start)
        finally:
            self.loop_depth -= 1

    def two_passes(self, body, entry, test, start):
        """Repeat silent passes until the iteration state is stable, then record once.

        Silent passes discard their matches, approvals, returns, warnings and
        helper budget. Each starts from the merge of the entry state and the
        previous pass, so values only grow and a chain of assignments one
        iteration apart settles within its length.
        """
        marks = (len(self.matches), len(self.approval_calls), len(self.returns))
        warn, spent = self.warn, self.budget[0]
        stable = False
        for _ in range(MAX_LOOP_PASSES):
            before = self.values.copy()
            self.warn = lambda *args, **kwargs: None
            try:
                for stmt in body:
                    self.visit(stmt)
            finally:
                self.warn = warn
                self.budget[0] = spent
                del self.matches[marks[0]:]
                del self.approval_calls[marks[1]:]
                del self.returns[marks[2]:]
            self.merge_loop(entry)
            if test is not None:
                self.visit(test)
            if start is not None:
                start()
            entry = (self.values.copy(), self.aliases.copy(), self.imports.copy(), self.helpers.copy())
            if self.values == before:
                stable = True
                break
        if not stable:
            self.warn(body[0], "loop analysis limit reached", self.scope.file)
        for stmt in body:
            self.visit(stmt)
        self.merge_loop(entry)

    def bind_target(self, target, value, expr=None):
        for item, _ in unpack(target, None):
            if isinstance(item, ast.Name):
                self.assign(item.id, expr, value)
            elif isinstance(item, ast.Subscript) and isinstance(item.value, ast.Name):
                name = item.value.id
                self.values[name] = combine([self.values.get(name, UNKNOWN), value])
            elif value.inputs or value.external:
                self.warn(item, "unsupported input assignment target", self.scope.file)

    def visit_Assign(self, node):
        if len(node.targets) == 1 and isinstance(node.targets[0], (ast.Tuple, ast.List)):
            pairs = [(t, e, self.visit(e)) for t, e in unpack(node.targets[0], node.value)]
            for target, expr, value in pairs:
                self.bind_target(target, value, expr)
        else:
            value = self.visit(node.value)
            for target in node.targets:
                self.bind_target(target, value, node.value)
        return UNKNOWN

    def visit_NamedExpr(self, node):
        value = self.visit(node.value)
        self.bind_target(node.target, value, node.value)
        return value

    def visit_ListComp(self, node):
        saved = {}
        tables = (self.values, self.aliases, self.helpers, self.imports)
        for gen in node.generators:
            value = self.visit(gen.iter)
            for target, _ in unpack(gen.target, None):
                if isinstance(target, ast.Name):
                    saved.setdefault(target.id, [table.get(target.id) for table in tables])
            self.bind_target(gen.target, value)
            for condition in gen.ifs:
                self.visit(condition)
        result = (combine([self.visit(node.key), self.visit(node.value)])
                  if isinstance(node, ast.DictComp) else self.visit(node.elt))
        for name, bindings in saved.items():
            for table, original in zip(tables, bindings):
                if original is None:
                    table.pop(name, None)
                else:
                    table[name] = original
        return result

    visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_ListComp

    def visit_Match(self, node):
        value = self.visit(node.subject)
        if value.inputs or value.external:
            self.warn(node, "unsupported input pattern binding", self.scope.file)
        for case in node.cases:
            self.visit(case)
        return UNKNOWN

    def visit_AnnAssign(self, node):
        if node.value:
            value = self.visit(node.value)
            self.bind_target(node.target, value, node.value)
        return UNKNOWN

    def visit_If(self, node):
        # Examine both alternatives from the same starting state. A constant
        # assignment on one path cannot clear a model input on another.
        self.visit(node.test)
        original = self.values.copy()
        aliases = self.aliases.copy()
        imports = self.imports.copy()
        helpers = self.helpers.copy()
        path, positive = path_check(node.test)
        if positive and path in original:
            self.values[path] = replace(original[path], checked_path=True)
        for statement in node.body:
            self.visit(statement)
        left, self.values = self.values, original
        left_aliases, self.aliases = self.aliases, aliases
        left_imports, self.imports = self.imports, imports
        left_helpers, self.helpers = self.helpers, helpers
        if not positive and path in original:
            self.values[path] = replace(original[path], checked_path=True)
        for statement in node.orelse:
            self.visit(statement)
        if isinstance(node.body[-1], (ast.Raise, ast.Return)):
            return UNKNOWN
        if node.orelse and isinstance(node.orelse[-1], (ast.Raise, ast.Return)):
            self.values = left
            self.aliases = left_aliases
            self.imports = left_imports
            self.helpers = left_helpers
            return UNKNOWN
        # An alias used as proof of encoding must agree across both paths.
        self.aliases = {k: v for k, v in self.aliases.items() if left_aliases.get(k) == v}
        self.imports = {k: v for k, v in self.imports.items() if left_imports.get(k) == v}
        self.helpers = {k: v for k, v in self.helpers.items() if left_helpers.get(k) == v}
        for name in left.keys() | self.values.keys():
            a, b = left.get(name, UNKNOWN), self.values.get(name, UNKNOWN)
            self.values[name] = a if a == b else combine([a, b])
        return UNKNOWN

    def snapshot(self):
        return self.values.copy(), self.aliases.copy(), self.imports.copy(), self.helpers.copy()

    def join(self, states):
        """Union values and keep only bindings that agree across all states."""
        names = set().union(*(state[0].keys() for state in states))
        self.values = {}
        for name in names:
            options = [state[0].get(name, UNKNOWN) for state in states]
            self.values[name] = options[0] if all(o == options[0] for o in options) else combine(options)
        tables = []
        for index in (1, 2, 3):
            first = states[0][index]
            tables.append({k: v for k, v in first.items() if all(s[index].get(k) == v for s in states[1:])})
        self.aliases, self.imports, self.helpers = tables

    def visit_Try(self, node):
        # A handler can start after any prefix of the try body.
        prefixes = [self.snapshot()]
        for statement in node.body:
            self.visit(statement)
            prefixes.append(self.snapshot())
        for statement in node.orelse:
            self.visit(statement)
        outcomes = [self.snapshot()]
        for handler in node.handlers:
            self.join(prefixes)
            if handler.type is not None:
                self.visit(handler.type)
            if handler.name:
                self.assign(handler.name, None, UNKNOWN)
            for statement in handler.body:
                self.visit(statement)
            if not (handler.body and isinstance(handler.body[-1], (ast.Raise, ast.Return))):
                outcomes.append(self.snapshot())
        self.join(outcomes)
        for statement in node.finalbody:
            self.visit(statement)
        return UNKNOWN

    visit_TryStar = visit_Try

    def visit_AugAssign(self, node):
        value = self.generic_visit(node)
        if isinstance(node.target, ast.Name):
            self.values[node.target.id] = value
        return UNKNOWN

    def visit_Import(self, node):
        names = dict(imports(node))
        project_imports = dict(self.scope.module.imports(node)) if self.scope.module else {}
        for name in names.keys() | project_imports.keys():
            self.assign(name, None, UNKNOWN)
        self.aliases.update(names)
        self.imports.update(project_imports)
        return UNKNOWN

    visit_ImportFrom = visit_Import

    def visit_FunctionDef(self, node):
        # Nested definitions have independent parameters and may never be called.
        return UNKNOWN

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef
    visit_Lambda = visit_FunctionDef
