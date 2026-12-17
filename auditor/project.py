"""Static index of Python files available inside a scan target."""

import ast
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath


@dataclass
class Module:
    file: str
    tree: ast.Module
    source: str | None
    functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = field(init=False)

    def __post_init__(self):
        self.functions = {
            node.name: node for node in self.tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

    @property
    def names(self) -> tuple[str, ...]:
        path = PurePosixPath(self.file)
        parts = path.parent.parts if path.name == "__init__.py" else path.with_suffix("").parts
        if not parts or not all(part.isidentifier() for part in parts):
            return ()
        name = ".".join(parts)
        # A common source root is supported alongside the scan root.
        return (name, ".".join(parts[1:])) if len(parts) > 1 and parts[0] == "src" else (name,)


class ProjectIndex:
    def __init__(self):
        self.modules: dict[str, Module] = {}
        self.by_name: dict[str, list[Module]] = defaultdict(list)

    def add(self, file: str, tree: ast.Module, source: str | None) -> None:
        module = Module(file, tree, source)
        self.modules[file] = module
        for name in module.names:
            self.by_name[name].append(module)
