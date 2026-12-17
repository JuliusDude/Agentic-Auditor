import ast
from pathlib import Path

from .analysis import analyze
from .detectors import secrets
from .finding import Finding, ScanResult
from .project import ProjectIndex
from .walker import sources


def scan(root: Path, *, max_bytes: int = 1024 * 1024) -> ScanResult:
    result = ScanResult()
    findings: set[Finding] = set()
    project = ProjectIndex()
    for file, text in sources(root, result, max_bytes):
        try:
            sensitive = secrets.detect(file, text)
            findings.update(sensitive)
        except Exception:
            # A third-party exception can contain the matched credential.
            result.diagnostics.append(f"{file}: secrets check failed")
            sensitive = None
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
