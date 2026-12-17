"""Narrow exclusions for local methods that only transform a value."""

import ast
from collections import Counter


def _transforms_argument(method: ast.FunctionDef) -> bool:
    if method.decorator_list or len(method.body) != 1 or len(method.args.args) != 2:
        return False
    statement = method.body[0]
    if not isinstance(statement, ast.Return):
        return False
    value = statement.value
    param = method.args.args[1].arg
    if isinstance(value, ast.Constant):
        return True
    if isinstance(value, ast.Name):
        return value.id == param
    if not isinstance(value, ast.Call) or value.keywords:
        return False
    if isinstance(value.func, ast.Name) and value.func.id == "len":
        return (len(value.args) == 1 and isinstance(value.args[0], ast.Name)
                and value.args[0].id == param)
    return (isinstance(value.func, ast.Attribute) and value.func.attr in
            {"lower", "upper", "strip", "casefold"} and not value.args
            and isinstance(value.func.value, ast.Name) and value.func.value.id == param)


def local_transforms(tree: ast.Module) -> dict[str, int]:
    """Require one unambiguous module-level constructor and no rebinding."""
    if not any(isinstance(node, ast.ClassDef) for node in tree.body):
        return {}
    classes = {}
    transforms = {}
    bindings = Counter()
    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            bindings[node.name] += 1
        elif isinstance(node, ast.arg):
            bindings[node.arg] += 1
        elif isinstance(node, ast.alias):
            bindings[node.asname or node.name.split(".")[0]] += 1
        elif isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, (ast.Store, ast.Del)):
            while isinstance(node, ast.Attribute):
                node = node.value
            if isinstance(node, ast.Name):
                bindings[node.id] += 1
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not (node.bases or node.keywords or node.decorator_list):
            body = node.body[int(ast.get_docstring(node) is not None):]
            if (len(body) == 1 and isinstance(body[0], ast.FunctionDef)
                    and _transforms_argument(body[0]) and bindings[node.name] == 1):
                classes[node.name] = body[0].name
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name) and not node.value.args
                and not node.value.keywords and node.value.func.id in classes):
            receiver = node.targets[0].id
            if bindings[receiver] == 1 and not bindings["len"]:
                transforms[f"{receiver}.{classes[node.value.func.id]}"] = node.lineno
    return transforms
