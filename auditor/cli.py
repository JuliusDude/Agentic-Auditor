import argparse
from pathlib import Path
import sys

from .graph import render_graph, render_graph_html
from .finding import SEVERITIES
from .report import COVERAGE, render
from .sarif import render_sarif
from .scanner import scan


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agent-auditor")
    commands = parser.add_subparsers(required=True)
    command = commands.add_parser("scan", description=COVERAGE, help="Analyze a local directory without running it")
    command.add_argument("path", type=Path)
    command.add_argument("--strict-secrets", action="store_true", help="Ignore secret allowlist comments")
    command.add_argument("--include-dir", action="append", default=[], metavar="NAME",
                         help="Scan an excluded directory name, e.g. build (repeatable)")
    command.add_argument("--config", type=Path, help="Operator-selected TOML policy")
    command.add_argument("--show-fixes", action="store_true")
    command.add_argument("--markdown", type=Path, metavar="NEW_REPORT")
    command.add_argument("--graph", type=Path, metavar="NEW_DOT",
                         help="Write linked agent permission paths as Graphviz DOT")
    command.add_argument("--graph-html", type=Path, metavar="NEW_HTML",
                         help="Write the permission graph as an offline HTML page linking each step to its source")
    command.add_argument("--sarif", type=Path, metavar="NEW_SARIF",
                         help="Write SARIF 2.1.0 findings and source traces")
    command.add_argument("--max-bytes", type=int, default=1024 * 1024)
    command.add_argument("--source-root", action="append", default=[], metavar="RELATIVE_DIRECTORY",
                         help="Index Python imports from a source directory inside the scan path (repeatable)")
    command.add_argument("--fail-on", choices=SEVERITIES, default="low",
                         help="Exit 1 for findings at or above this severity (default: low)")
    args = parser.parse_args(argv)
    if args.max_bytes < 1:
        parser.error("--max-bytes must be positive")
    result = scan(args.path, max_bytes=args.max_bytes, source_roots=args.source_root, config=args.config,
                  strict_secrets=args.strict_secrets, include_dirs=args.include_dir)
    print(render(result, show_fixes=args.show_fixes), end="")
    if args.markdown:
        try:
            with args.markdown.open("x", encoding="utf-8") as stream:
                stream.write(render(result, markdown=True, show_fixes=args.show_fixes))
        except OSError:
            print("Unable to create report. Choose a new, writable path.", file=sys.stderr)
            return 2
    if args.graph:
        try:
            with args.graph.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(render_graph(result))
        except OSError:
            print("Unable to create graph. Choose a new, writable path.", file=sys.stderr)
            return 2
    if args.graph_html:
        try:
            with args.graph_html.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(render_graph_html(result, scan_root=args.path, destination=args.graph_html))
        except OSError:
            print("Unable to create graph page. Choose a new, writable path.", file=sys.stderr)
            return 2
    if args.sarif:
        try:
            with args.sarif.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(render_sarif(result))
        except OSError:
            print("Unable to create SARIF report. Choose a new, writable path.", file=sys.stderr)
            return 2
    return result.status(args.fail_on)


if __name__ == "__main__":
    sys.exit(main())
