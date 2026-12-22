"""Render the permission paths supported by AGT006 evidence."""

import json

from .finding import ScanResult, Step


SEVERITY = ("low", "medium", "high", "critical")
RISK_COLOR = {"low": "#475569", "medium": "#a15c07", "high": "#b91c1c", "critical": "#881337"}


def _quoted(text: str) -> str:
    # Plain quoted DOT labels have no active markup. Retain visible characters
    # and escape backslashes before Graphviz can interpret its label macros.
    visible = "".join(char if char.isprintable() else " " for char in text)
    return json.dumps(visible, ensure_ascii=False)


def render_graph(result: ScanResult) -> str:
    """Distinguish data movement, tool availability, and recognized approval."""
    nodes: dict[tuple[Step, ...], int] = {}
    edges: dict[tuple[int, int], str | None] = {}
    paths = sorted({(finding.trace, finding.severity) for finding in result.findings
                    if finding.rule_id == "AGT006" and finding.trace})
    for trace, severity in paths:
        invocation = next((i for i, step in enumerate(trace) if step.kind in {"invoke", "tool_result"}), None)
        if invocation is None:
            continue
        previous = None
        for index, step in enumerate(trace):
            if index < invocation:
                key = trace[:index + 1]
            else:
                # Join paths at the receiving invocation. Keep downstream
                # helper nodes within that invocation's tool path.
                key = trace[invocation:index + 1]
            current = nodes.setdefault(key, len(nodes))
            if previous is not None:
                edge = (previous, current)
                if index <= invocation:
                    edges[edge] = None
                else:
                    existing = edges.get(edge)
                    edges[edge] = max((existing or severity, severity), key=SEVERITY.index)
            previous = current

    title = "Agent permission graph"
    if result.diagnostics:
        title += " — partial scan"
    if not nodes:
        title += " — no linked paths found"
    lines = [
        "digraph agent_permissions {",
        f"  graph [rankdir=LR, labelloc=t, label={_quoted(title)}];",
        '  node [shape=box, fontname="sans-serif"];',
        '  edge [fontname="sans-serif"];',
    ]
    approval_nodes = set()
    for key, number in nodes.items():
        step = key[-1]
        label = _quoted(f"{step.label} ({step.file}:{step.line})")
        shape = {"graph_node": "hexagon", "invoke": "ellipse", "tool_result": "ellipse", "approval": "diamond"}.get(step.kind, "box")
        if step.kind == "approval":
            approval_nodes.add(number)
        lines.append(f"  n{number} [shape={shape}, label={label}];")
    for (start, end), severity in edges.items():
        if severity is None:
            attrs = 'style=solid, color="#1d4ed8", label="data"'
        elif end in approval_nodes:
            attrs = 'style=dotted, color="#6d28d9", label="approval"'
        else:
            color = RISK_COLOR[severity]
            attrs = f'style=dashed, color="{color}", label="capability ({severity})"'
        lines.append(f"  n{start} -> n{end} [{attrs}];")
    return "\n".join([*lines, "}", ""])
