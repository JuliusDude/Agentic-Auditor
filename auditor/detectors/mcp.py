"""Static checks for recognized MCP configurations. Never launch a server."""

import json
import ntpath
import posixpath
from pathlib import PureWindowsPath
import re

from ..finding import Finding
from .secrets import credential_finding


def invalid_constant(value):
    raise ValueError("non-JSON numeric constant")


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def string_lines(source):
    # Valid JSON strings cannot span physical lines. Consume keys and values
    # in document order to distinguish repeated values on different lines.
    for line, text in enumerate(source.split("\n"), 1):
        for _ in re.finditer(r'"(?:[^"\\]|\\.)*"', text):
            yield line


def locations(value, lines, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            next(lines)
            yield from locations(child, lines, (*path, key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from locations(child, lines, (*path, index))
    elif isinstance(value, str):
        yield path, next(lines)


def server_command(command, args):
    program = PureWindowsPath(command).name.lower().removesuffix(".exe").removesuffix(".cmd")
    if program == "npm" and args[:1] == ["exec"]:
        args = args[1:]
        if args and args[0] in {"--yes", "-y"}:
            args = args[1:]
        if args[:1] != ["--"] or len(args) < 2:
            return "", []
        return args[1], args[2:]
    if program == "uv" and args[:2] == ["tool", "run"]:
        program, args = "uvx", args[2:]
    if program == "uvx" and args[:1] == ["--from"]:
        if len(args) < 3 or args[1] != args[2]:
            return "", []
        return args[2], args[3:]
    if program in {"npx", "uvx"}:
        if args and args[0] in {"-y", "--yes"}:
            args = args[1:]
        if not args:
            return "", []
        return args[0], args[1:]
    return program, args


def broad_shell(program, args):
    if program != "host-terminal-mcp":
        return False
    mode = None
    for index, arg in enumerate(args):
        if arg == "--mode" and index + 1 < len(args):
            mode = args[index + 1]
        elif arg.startswith("--mode="):
            mode = arg.partition("=")[2]
    return mode == "allow_all"


def filesystem_root(path):
    if path.startswith("/") and posixpath.normpath(path) in {"/", "//"}:
        return True
    normalized = PureWindowsPath(ntpath.normpath(path))
    return bool(normalized.root and normalized == PureWindowsPath(normalized.anchor))


def broad_filesystem(program, options):
    package = "@modelcontextprotocol/server-filesystem"
    if program not in {"mcp-server-filesystem", package} and not program.startswith(package + "@"):
        return False
    return any(filesystem_root(arg.removeprefix("--read-only-dir=")) for arg in options)


CREDENTIAL_NAME = re.compile(r"(?:^|_)(?:api_?key|auth_?key|token|password|passwd|secret|authorization)$", re.I)
REFERENCE = re.compile(r"\$(?:\{(?:env:|input:)?[\w.-]+\}|[\w]+)|%[\w]+%", re.I)


def embedded(name, value):
    if not isinstance(value, str) or not CREDENTIAL_NAME.search(name.replace("-", "_")):
        return False
    literal = value.strip().removeprefix("Bearer ").strip()
    return bool(literal and not REFERENCE.fullmatch(literal))


def credentials(server):
    env = server.get("env")
    if isinstance(env, dict):
        for key, value in env.items():
            if embedded(key, value):
                yield "env", key
    args = server.get("args")
    if not isinstance(args, list):
        return
    for index, arg in enumerate(args):
        if not isinstance(arg, str):
            continue
        name, separator, value = arg.lstrip("-").partition("=")
        if arg.lower().startswith("authorization:"):
            if embedded("authorization", arg.partition(":")[2]):
                yield "args", index
        elif separator:
            if embedded(name, value):
                yield "args", index
        elif arg.startswith("--") and index + 1 < len(args):
            following = args[index + 1]
            if isinstance(following, str) and not following.startswith("--") and embedded(name, following):
                yield "args", index + 1


def detect(file, source):
    document = json.loads(source, object_pairs_hook=unique_object, parse_constant=invalid_constant)
    if not isinstance(document, dict):
        raise ValueError("expected an MCP object")
    lines = dict(locations(document, string_lines(source)))
    for section in ("mcpServers", "servers"):
        servers = document.get(section)
        if not isinstance(servers, dict):
            continue
        for name, server in servers.items():
            if not isinstance(server, dict):
                continue
            for field, key in credentials(server):
                yield credential_finding(file, lines[section, name, field, key])
            if server.get("disabled") is True or server.get("enabled") is False:
                continue
            command = server.get("command")
            args = server.get("args", [])
            if not isinstance(command, str) or not isinstance(args, list) or not all(isinstance(a, str) for a in args):
                continue
            program, options = server_command(command, args)
            line = lines[section, name, "command"]
            if broad_shell(program, options):
                yield Finding("AGT008", file, line, "Broad MCP shell access",
                              "The terminal server allows commands by default.",
                              "Require confirmation or allow only specific commands.",
                              severity="critical")
            if broad_filesystem(program, options):
                yield Finding("AGT009", file, line, "Broad MCP filesystem access",
                              "The filesystem server includes an entire filesystem or share root.",
                              "Expose only the directories required by this agent.")
