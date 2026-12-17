import ast
import difflib
import re

from .templates import replacement
from ..detectors import secrets


def _diff(file, before, after):
    revised = "".join(after)
    try:
        ast.parse(revised)
    except (SyntaxError, ValueError, RecursionError):
        return None
    # The scanner already screened the original file. Check the revised
    # source independently and fail closed if the credential backend fails.
    try:
        if secrets.detect(file, revised):
            return None
    except Exception:
        return None
    return "".join(difflib.unified_diff(before, after, f"a/{file}", f"b/{file}", n=0))


def operation_preview(file: str, source: str | None, line: int, rule: str,
                      fn, aliases: dict[str, str]) -> str | None:
    if not source or not re.fullmatch(r"[\w./ -]+", file):
        return None
    changed = replacement(fn, rule, line, aliases)
    if not changed:
        return None
    before = source.splitlines(keepends=True)
    if len(before) != source.count("\n") + int(not source.endswith("\n")):
        return None
    statement = before[line - 1]
    # Refuse comments, multiple statements, escaped text, control characters,
    # or missing final newline rather than leaking context or mangling a patch.
    if not re.fullmatch(r"[a-zA-Z0-9_ .,'\"(){}=*?]+\r?\n", statement):
        return None
    indent = statement[:len(statement) - len(statement.lstrip())]
    newline = "\r\n" if statement.endswith("\r\n") else "\n"
    after = before.copy()
    after[line - 1] = indent + changed + newline
    return _diff(file, before, after)


def approval_preview(file: str, source: str | None, line: int) -> str | None:
    """Only the demo's exact dispatch shape has a known approval contract."""
    if not source or not re.fullmatch(r"[\w./ -]+", file):
        return None
    before = source.splitlines(keepends=True)
    statement = before[line - 1]
    if statement.strip() != "outbox.send(recipient, body)":
        return None
    indent = statement[:len(statement) - len(statement.lstrip())]
    newline = "\r\n" if statement.endswith("\r\n") else "\n"
    guard = [
        f"{indent}if not approvals.consume(recipient, body):{newline}",
        f'{indent}    return "Approval required"{newline}',
    ]
    after = before[:line - 1] + guard + before[line - 1:]
    # Zero context keeps arbitrary source lines out of reports.
    return _diff(file, before, after)
