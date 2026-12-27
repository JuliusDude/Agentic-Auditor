"""Bounded, read-only input discovery. Never follow directory junctions."""

import stat
from pathlib import Path
from typing import Iterator

from .finding import ScanResult

# Recognized MCP client configuration files with mcpServers or servers entries.
MCP_CONFIGS = frozenset({"mcp.json", ".mcp.json", "claude_desktop_config.json"})
# Configuration files checked only for credentials (AGT007).
CREDENTIAL_SUFFIXES = frozenset({".yml", ".yaml"})

EXCLUDE = {
    ".git", ".hg", ".svn", ".venv", "venv", "__pycache__", ".pytest_cache",
    ".uv-cache", ".mypy_cache", ".tox", "node_modules", "build", "dist",
}


def sources(root: Path, result: ScanResult, limit: int, include_dirs=()) -> Iterator[tuple[str, str]]:
    excluded = EXCLUDE.difference(name.lower() for name in include_dirs)

    def visit(path: Path):
        name = path.relative_to(root).as_posix()
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or (
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                result.skipped.append(name)
                result.excluded += 1
                return
            if stat.S_ISDIR(info.st_mode):
                if path != root and path.name.lower() in excluded:
                    result.skipped.append(name)
                    result.excluded += 1
                    return
                for child in sorted(path.iterdir(), key=lambda p: p.name):
                    yield from visit(child)
                return
            if not stat.S_ISREG(info.st_mode) or not (
                path.suffix.lower() in {".py", *CREDENTIAL_SUFFIXES} or path.name.lower().startswith(".env.")
                or path.name.lower() in {".env", ".envrc", *MCP_CONFIGS}
            ):
                result.skipped.append(name)
                result.excluded += 1
                return
            with path.open("rb") as stream:
                data = stream.read(limit + 1)
            if len(data) > limit:
                result.diagnostics.append(f"{name}: exceeds size limit")
                return
            text = data.decode("utf-8-sig")
        except (OSError, UnicodeError, RecursionError):
            result.diagnostics.append(f"{name}: unable to read input as UTF-8")
            return
        result.scanned += 1
        yield name, text

    if not root.is_dir():
        result.diagnostics.append("Supply a readable project directory")
        return
    yield from visit(root)
    if not result.scanned:
        result.diagnostics.append("No supported files were read")
