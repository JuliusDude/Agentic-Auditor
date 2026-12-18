import ast
from json import JSONDecodeError
from collections.abc import Iterable
from pathlib import Path, PureWindowsPath

from .analysis import analyze
from .detectors import mcp, secrets
from .finding import Finding, ScanResult
from .project import ProjectIndex
from .walker import sources


def scan(root: Path, *, max_bytes: int = 1024 * 1024, source_roots: Iterable[str | Path] = ()) -> ScanResult:
    result = ScanResult()
    findings: set[Finding] = set()
    prefixes = []
    for source_root in source_roots:
        prefix = PureWindowsPath(source_root)
        if prefix.anchor or ".." in prefix.parts:
            result.diagnostics.append("Source roots must be relative paths within the scan directory")
        elif prefix.parts:
            prefixes.append(prefix.parts)
    project = ProjectIndex(prefixes)
    for file, text in sources(root, result, max_bytes):
        try:
            sensitive = secrets.detect(file, text)
            findings.update(sensitive)
        except Exception:
            # A third-party exception can contain the matched credential.
            result.diagnostics.append(f"{file}: secrets check failed")
            sensitive = None
        if Path(file).name.lower() == "mcp.json":
            try:
                findings.update(mcp.detect(file, text))
            except JSONDecodeError as error:
                result.diagnostics.append(f"{file}:{error.lineno}: invalid MCP JSON")
            except (ValueError, RecursionError):
                result.diagnostics.append(f"{file}: invalid or ambiguous MCP JSON")
        if not file.lower().endswith(".py"):
            continue
        try:
            tree = ast.parse(text, filename=file)
            project.add(file, tree, text if sensitive == [] else None)
        except SyntaxError as error:
            result.diagnostics.append(f"{file}:{error.lineno}: invalid Python")
        except (RecursionError, ValueError, OverflowError):
            result.diagnostics.append(f"{file}: unsupported Python input")
    for module in project.modules.values():
        try:
            findings.update(analyze(module.file, module.tree, module.source, result.diagnostics, project))
        except (RecursionError, ValueError, OverflowError):
            result.diagnostics.append(f"{module.file}: unsupported Python input")
    result.findings = sorted(findings, key=Finding.sort_key)
    return result
