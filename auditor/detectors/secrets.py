import ast
import re

from ..notebook import is_python

from ..finding import Finding


ASSEMBLED_NAMES = {"api_key", "auth_key", "client_secret", "password", "passwd"}
TOKEN_NAMES = {"access_token"}
MAX_LITERAL = 512
ENV_ASSIGNMENT = re.compile(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)")
# Name endings that identify a credential. A bare KEY or TOKENS suffix is too broad.
CREDENTIAL_SUFFIXES = (
    "API_KEY", "SECRET_KEY", "PRIVATE_KEY", "ACCESS_KEY", "AUTH_KEY", "SECRET", "TOKEN",
    "PASSWORD", "PASSWD", "PWD", "CREDENTIAL", "CREDENTIALS",
)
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
    screened = TUTORIAL_LITERAL.sub("''", source) if is_python(file) else source
    with default_settings() as settings:
        settings.disable_filters("detect_secrets.filters.common.is_ignored_due_to_verification_policies")
        if strict:
            settings.disable_filters("detect_secrets.filters.allowlist.is_line_allowlisted")
        matches = _process_line_based_plugins(
            lines=list(enumerate(screened.splitlines(), 1)), filename=file,
        )
        lines = {match.line_number for match in matches}
    if is_python(file):
        lines.update(python_credential_lines(source))
    if is_env_file(file):
        lines.update(env_credential_lines(file, source, strict=strict))
    return [credential_finding(file, number) for number in sorted(lines)]


def is_env_file(file: str) -> bool:
    name = file.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name in {".env", ".envrc"} or name.startswith(".env.")


def env_credential_lines(file: str, source: str, *, strict=False) -> set[int]:
    """Report unquoted dotenv values. detect-secrets only reports quoted ones there."""
    from types import SimpleNamespace
    from detect_secrets.filters.allowlist import is_line_allowlisted

    found = set()
    previous = ""
    for number, line in enumerate(source.splitlines(), 1):
        value = env_value(line)
        if (value is not None and plausible_secret(value)
                and (strict or not is_line_allowlisted(file, line, SimpleNamespace(previous_line=previous)))):
            found.add(number)
        previous = line
    return found


def env_value(line: str) -> str | None:
    """Return the value of a credential-named assignment, or None."""
    match = ENV_ASSIGNMENT.fullmatch(line)
    if not match or not credential_name(match.group(1)):
        return None
    raw = match.group(2).strip()
    if raw[:1] in {"'", '"'}:
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else None
    # An unquoted value ends at whitespace followed by a comment.
    return re.split(r"\s+#", raw, maxsplit=1)[0].strip()


def credential_name(name: str) -> bool:
    upper = name.upper()
    return upper.endswith("APIKEY") or any(
        upper == suffix or upper.endswith("_" + suffix) for suffix in CREDENTIAL_SUFFIXES)


def plausible_secret(value: str) -> bool:
    """Skip references, command substitution, placeholders and short or repetitive values."""
    if value.startswith("$") or "${" in value or "$(" in value:
        return False
    if re.match(r"(?:your|example|placeholder|replace|changeme|dummy)(?:[_-]|$)", value, re.I):
        return False
    return len(set(value)) >= 6 and re.fullmatch(r"[^\s<>\x00-\x1f]{8,512}", value) is not None


def credential_finding(file, number):
    return Finding("AGT007", file, number, "Possible credential [REDACTED]",
                   "A credential pattern appears in a local file.",
                   "Remove embedded credentials and rotate any exposed values.",
                   confidence="medium")
