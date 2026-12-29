"""Static index of Python files available inside a scan target."""

import ast
from collections import defaultdict
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import PurePosixPath


@dataclass(frozen=True)
class ImportBinding:
    module: str
    member: str | None = None


class AmbiguousImport(ValueError):
    pass


@dataclass
class Module:
    file: str
    tree: ast.Module
    source: str | None
    source_roots: tuple[tuple[str, ...], ...] = (("src",),)
    functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = field(init=False)

    def __post_init__(self):
        self.functions = {
            node.name: node for node in self.tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

    @property
    def names(self) -> tuple[str, ...]:
        path = PurePosixPath(self.file)
        if path.suffix.lower() == ".ipynb":
            return ()  # Notebooks are not importable modules.
        parts = path.parent.parts if path.name == "__init__.py" else path.with_suffix("").parts
        prefixes = [(), *self.source_roots]
        names = (parts[len(prefix):] for prefix in prefixes if parts[:len(prefix)] == prefix)
        return tuple(dict.fromkeys(".".join(name) for name in names
                                   if name and all(part.isidentifier() for part in name)))

    def imports(self, statement):
        if isinstance(statement, ast.Import):
            for item in statement.names:
                root = item.name.split(".")[0]
                yield item.asname or root, ImportBinding(item.name if item.asname else root)
        elif isinstance(statement, ast.ImportFrom):
            module = statement.module or ""
            if statement.level:
                if not self.names:
                    return
                package = self.names[-1].split(".")
                if PurePosixPath(self.file).name != "__init__.py":
                    package.pop()
                if len(package) < statement.level:
                    return
                prefix = package[:len(package) - statement.level + 1]
                module = ".".join([*prefix, *([module] if module else [])])
            for item in statement.names:
                if item.name != "*":
                    yield item.asname or item.name, ImportBinding(module, item.name)

    @cached_property
    def exports(self):
        """Resolve explicit declarations and avoid stale bindings after reassignment."""
        names = {}
        for node in self.tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update(self.imports(node))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names[node.name] = node
            elif isinstance(node, ast.ClassDef):
                names[node.name] = node
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Delete)):
                for target in getattr(node, "targets", [getattr(node, "target", None)]):
                    if isinstance(target, ast.Name):
                        names.pop(target.id, None)
        return names


class ProjectIndex:
    def __init__(self, source_roots=()):
        self.send_functions = set()
        self.trusted_stores = set()
        self.source_roots = tuple(sorted({("src",), *source_roots}, key=lambda parts: (len(parts), parts)))
        self.modules: dict[str, Module] = {}
        self.by_name: dict[str, list[Module]] = defaultdict(list)
        # Decorated tool functions, and the ids of functions some agent registers.
        self.tool_definitions: list[tuple[Module, ast.FunctionDef | ast.AsyncFunctionDef]] = []
        self.registered: set[int] = set()

    def add(self, file: str, tree: ast.Module, source: str | None) -> None:
        module = Module(file, tree, source, self.source_roots)
        self.modules[file] = module
        for name in module.names:
            self.by_name[name].append(module)

    def resolve(self, expression, bindings, kinds=(ast.FunctionDef, ast.AsyncFunctionDef)):
        """Resolve a direct imported function or a function on an imported module.

        `kinds=(ast.ClassDef,)` resolves an imported class instead.
        """
        attributes = []
        while isinstance(expression, ast.Attribute):
            attributes.insert(0, expression.attr)
            expression = expression.value
        if not isinstance(expression, ast.Name) or expression.id not in bindings:
            return None
        binding = bindings[expression.id]
        parts = [binding.module, *([binding.member] if binding.member else []), *attributes]
        if len(parts) < 2:
            return None
        module, name = ".".join(parts[:-1]), parts[-1]
        seen = set()
        while (module, name) not in seen and len(seen) < 32:
            seen.add((module, name))
            candidates = self.by_name.get(module, ())
            if len(candidates) > 1:
                raise AmbiguousImport(module)
            if not candidates:
                return None
            candidate = candidates[0]
            symbol = candidate.exports.get(name)
            if isinstance(symbol, kinds):
                return candidate, symbol
            if not isinstance(symbol, ImportBinding) or symbol.member is None:
                return None
            module, name = symbol.module, symbol.member
        return None
