import ast
import re

from ..finding import Finding


ASSEMBLED_NAMES = {"api_key", "auth_key", "client_secret", "password", "passwd"}
TOKEN_NAMES = {"access_token"}
MAX_LITERAL = 512
TUTORIAL_LITERAL = re.compile(
    r"""(["'])your_(?:api_key|access_token|password|client_secret)\1""", re.I
)


def static_string(node: ast.expr, depth: int = 0) -> str | None:
    """Recognize bounded literal strings, concatenation and literal joins."""
    if depth >= 8:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value if len(node.value) <= MAX_LITERAL else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = static_string(node.left, depth + 1)
        right = static_string(node.right, depth + 1)
        if left is not None and right is not None and len(left) + len(right) <= MAX_LITERAL:
            return left + right
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "join" and isinstance(node.func.value, ast.Constant)
            and isinstance(node.func.value.value, str) and len(node.args) == 1
            and not node.keywords and isinstance(node.args[0], (ast.List, ast.Tuple))
            and len(node.args[0].elts) <= 32):
        separator = static_string(node.func.value)
        parts = [static_string(part, depth + 1) for part in node.args[0].elts]
        if separator is None or any(part is None for part in parts):
            return None
        length = sum(map(len, parts)) + max(0, len(parts) - 1) * len(separator)
        return separator.join(parts) if length <= MAX_LITERAL else None
    return None


def python_credential_lines(source: str) -> set[int]:
    """Return locations only. Never resolve runtime names or invoke target code."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        # The line scanner still covers malformed Python.
        return set()
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        else:
            continue
        names = {target.id.lower() for target in targets if isinstance(target, ast.Name)}
        if not names & (ASSEMBLED_NAMES | TOKEN_NAMES):
            continue
        value = static_string(node.value)
        if not value or re.match(r"(?:your|example|placeholder|replace|changeme)(?:[_-]|$)", value, re.I):
            continue
        if names & TOKEN_NAMES and re.fullmatch(r"[A-Za-z0-9_.~+/-]{16,512}={0,2}", value):
            if len(set(value)) >= 8 and re.search("[A-Za-z]", value) and re.search("[0-9]", value):
                found.add(node.lineno)
        if names & ASSEMBLED_NAMES and not isinstance(node.value, ast.Constant):
            if len(set(value)) >= 6 and re.fullmatch(r"[^\s<>\x00-\x1f]{8,512}", value):
                found.add(node.lineno)
    return found


def detect(file: str, source: str, *, strict=False) -> list[Finding]:
    # Pinned detect-secrets 1.5.0. Its line processor lets us reuse the bounded
    # input without reopening a path or reading a target-supplied baseline.
    from detect_secrets.core.scan import _process_line_based_plugins
    from detect_secrets.settings import default_settings

    # Mask only a whole placeholder literal. A second value on the same
    # physical line must still reach the line-based plugins.
    screened = TUTORIAL_LITERAL.sub("''", source) if file.lower().endswith(".py") else source
    with default_settings() as settings:
        settings.disable_filters("detect_secrets.filters.common.is_ignored_due_to_verification_policies")
        if strict:
            settings.disable_filters("detect_secrets.filters.allowlist.is_line_allowlisted")
        matches = _process_line_based_plugins(
            lines=list(enumerate(screened.splitlines(), 1)), filename=file,
        )
        lines = {match.line_number for match in matches}
    if file.lower().endswith(".py"):
        lines.update(python_credential_lines(source))
    return [credential_finding(file, number) for number in sorted(lines)]


def credential_finding(file, number):
    return Finding("AGT007", file, number, "Possible credential [REDACTED]",
                   "A credential pattern appears in a local file.",
                   "Remove embedded credentials and rotate any exposed values.",
                   confidence="medium")
