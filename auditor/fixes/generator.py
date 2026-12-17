import ast
import difflib
import re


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
    try:
        ast.parse("".join(after))
    except (SyntaxError, ValueError):
        return None
    # Zero context keeps arbitrary source lines out of reports.
    return "".join(difflib.unified_diff(before, after, f"a/{file}", f"b/{file}", n=0))
