import ast
import tomllib
from json import JSONDecodeError
from collections.abc import Iterable
from pathlib import Path, PureWindowsPath

from .analysis import analyze, unregistered_findings
from .detectors import mcp, secrets
from .finding import Finding, ScanResult
from .notebook import is_python
from .project import ProjectIndex
from .walker import MCP_CONFIGS, sources


def scan(root: Path, *, max_bytes: int = 1024 * 1024, source_roots: Iterable[str | Path] = (),
         config: Path | None = None, include_dirs: Iterable[str] = (), strict_secrets=False) -> ScanResult:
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
    if config is not None:
        try:
            options = tomllib.loads(config.read_text(encoding="utf-8-sig"))
            if options.keys() - {"send_functions", "trusted_stores"}:
                raise ValueError
            for key, names in options.items():
                if not isinstance(names, list) or not all(
                    isinstance(name, str) and all(part.isidentifier() for part in name.split("."))
                    for name in names
                ):
                    raise ValueError
            project.send_functions.update(options.get("send_functions", []))
            project.trusted_stores.update(options.get("trusted_stores", []))
        except (ValueError, OSError):
            result.diagnostics.append("Invalid or unreadable auditor config")
    for file, text in sources(root, result, max_bytes, include_dirs):
        try:
            sensitive = secrets.detect(file, text, strict=True) if strict_secrets else secrets.detect(file, text)
            findings.update(sensitive)
        except Exception:
            # A third-party exception can contain the matched credential.
            result.diagnostics.append(f"{file}: secrets check failed")
            sensitive = None
        if Path(file).name.lower() in MCP_CONFIGS:
            try:
                findings.update(mcp.detect(file, text))
            except JSONDecodeError as error:
                result.diagnostics.append(f"{file}:{error.lineno}: invalid MCP JSON")
            except (ValueError, RecursionError):
                result.diagnostics.append(f"{file}: invalid or ambiguous MCP JSON")
        if not is_python(file):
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
    try:
        findings.update(unregistered_findings(project, result.diagnostics))
    except (RecursionError, ValueError, OverflowError):
        result.diagnostics.append("unregistered tool analysis failed")
    result.findings = sorted(findings, key=Finding.sort_key)
    return result
