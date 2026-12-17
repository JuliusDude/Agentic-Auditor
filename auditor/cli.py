import argparse
from pathlib import Path
import sys

from .graph import render_graph
from .report import render
from .scanner import scan


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agent-auditor")
    commands = parser.add_subparsers(required=True)
    command = commands.add_parser("scan", help="Analyze a local directory without running it")
    command.add_argument("path", type=Path)
    command.add_argument("--show-fixes", action="store_true")
    command.add_argument("--markdown", type=Path, metavar="NEW_REPORT")
    command.add_argument("--graph", type=Path, metavar="NEW_DOT",
                         help="Write linked agent permission paths as Graphviz DOT")
    command.add_argument("--max-bytes", type=int, default=1024 * 1024)
    args = parser.parse_args(argv)
    if args.max_bytes < 1:
        parser.error("--max-bytes must be positive")
    result = scan(args.path, max_bytes=args.max_bytes)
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
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
