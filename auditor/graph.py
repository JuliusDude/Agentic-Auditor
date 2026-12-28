"""Render the permission paths supported by AGT006 evidence."""

from dataclasses import dataclass, field
import html
import json
import os
from pathlib import Path
from urllib.parse import quote

from .finding import ScanResult, Step


SEVERITY = ("low", "medium", "high", "critical")
RISK_COLOR = {"low": "#475569", "medium": "#a15c07", "high": "#b91c1c", "critical": "#881337"}
SHAPES = {"graph_node": "hexagon", "invoke": "ellipse", "tool_result": "ellipse", "approval": "diamond"}


@dataclass
class PermissionGraph:
    """Nodes keyed by trace prefix, and edges labelled with path severity."""

    nodes: dict[tuple[Step, ...], int] = field(default_factory=dict)
    edges: dict[tuple[int, int], str | None] = field(default_factory=dict)
    findings: dict[int, set[tuple[str, str, int]]] = field(default_factory=dict)

    @property
    def approval_nodes(self) -> set[int]:
        return {number for key, number in self.nodes.items() if key[-1].kind == "approval"}

    def edge_kind(self, edge: tuple[int, int]) -> str:
        if self.edges[edge] is None:
            return "data"
        return "approval" if edge[1] in self.approval_nodes else "capability"


def build_graph(result: ScanResult) -> PermissionGraph:
    """Join AGT006 traces into one graph shared by the DOT and HTML views."""
    graph = PermissionGraph()
    nodes, edges = graph.nodes, graph.edges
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
            graph.findings.setdefault(current, set()).add((severity, trace[0].file, trace[0].line))
            if previous is not None:
                edge = (previous, current)
                if index <= invocation:
                    edges[edge] = None
                else:
                    existing = edges.get(edge)
                    edges[edge] = max((existing or severity, severity), key=SEVERITY.index)
            previous = current
    return graph


def _title(result: ScanResult, graph: PermissionGraph) -> str:
    title = "Agent permission graph"
    if result.diagnostics:
        title += " — partial scan"
    if not graph.nodes:
        title += " — no linked paths found"
    return title


def _quoted(text: str) -> str:
    # Plain quoted DOT labels have no active markup. Retain visible characters
    # and escape backslashes before Graphviz can interpret its label macros.
    visible = "".join(char if char.isprintable() else " " for char in text)
    return json.dumps(visible, ensure_ascii=False)


def render_graph(result: ScanResult) -> str:
    """Distinguish data movement, tool availability, and recognized approval."""
    graph = build_graph(result)
    lines = [
        "digraph agent_permissions {",
        f"  graph [rankdir=LR, labelloc=t, label={_quoted(_title(result, graph))}];",
        '  node [shape=box, fontname="sans-serif"];',
        '  edge [fontname="sans-serif"];',
    ]
    for key, number in graph.nodes.items():
        step = key[-1]
        label = _quoted(f"{step.label} ({step.file}:{step.line})")
        lines.append(f"  n{number} [shape={SHAPES.get(step.kind, 'box')}, label={label}];")
    for edge, severity in graph.edges.items():
        kind = graph.edge_kind(edge)
        if kind == "data":
            attrs = 'style=solid, color="#1d4ed8", label="data"'
        elif kind == "approval":
            attrs = 'style=dotted, color="#6d28d9", label="approval"'
        else:
            attrs = f'style=dashed, color="{RISK_COLOR[severity]}", label="capability ({severity})"'
        lines.append(f"  n{edge[0]} -> n{edge[1]} [{attrs}];")
    return "\n".join([*lines, "}", ""])


def source_link(file: str, line: int, scan_root: Path | None = None, destination: Path | None = None) -> str:
    """Link a trace location relative to the page that will display it."""
    target = file
    if scan_root is not None and destination is not None:
        source = (Path(scan_root) / file).resolve()
        try:
            target = Path(os.path.relpath(source, Path(destination).resolve().parent)).as_posix()
        except ValueError:
            # Different Windows drives have no relative path.
            return f"{source.as_uri()}#L{line}"
    return f"{quote(target, safe='/._-~')}#L{line}"


NODE_WIDTH, NODE_HEIGHT, COLUMN_GAP, ROW_GAP, MARGIN = 230, 56, 70, 22, 16


def _layout(graph: PermissionGraph) -> dict[int, tuple[int, int]]:
    """Place nodes in columns by longest path from a source, in insertion order."""
    rank = {number: 0 for number in graph.nodes.values()}
    # Paths join at a shared invocation, so an edge can lead to an earlier
    # node. Relax until stable; the bound also stops on an unexpected cycle.
    for _ in range(len(rank)):
        changed = False
        for start, end in sorted(graph.edges):
            if rank[end] < rank[start] + 1 <= len(rank):
                rank[end] = rank[start] + 1
                changed = True
        if not changed:
            break
    rows: dict[int, int] = {}
    position = {}
    for number in sorted(rank):
        column = rank[number]
        row = rows.get(column, 0)
        rows[column] = row + 1
        position[number] = (MARGIN + column * (NODE_WIDTH + COLUMN_GAP), MARGIN + row * (NODE_HEIGHT + ROW_GAP))
    return position


def _visible(text: str) -> str:
    return "".join(char if char.isprintable() else " " for char in text)


def _short(text: str, limit: int = 30) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def render_graph_html(result: ScanResult, scan_root: Path | None = None, destination: Path | None = None) -> str:
    """Write a self-contained page whose nodes link to their trace locations."""
    graph = build_graph(result)
    title = _title(result, graph)
    position = _layout(graph)
    esc = lambda text: html.escape(_visible(str(text)), quote=True)
    width = max((x for x, _ in position.values()), default=0) + NODE_WIDTH + MARGIN
    height = max((y for _, y in position.values()), default=0) + NODE_HEIGHT + MARGIN

    data = {"nodes": {}, "edges": []}
    svg_edges, svg_nodes, rows = [], [], []
    for edge, severity in graph.edges.items():
        kind = graph.edge_kind(edge)
        (x1, y1), (x2, y2) = position[edge[0]], position[edge[1]]
        x1, y1, x2, y2 = x1 + NODE_WIDTH, y1 + NODE_HEIGHT // 2, x2, y2 + NODE_HEIGHT // 2
        bend = max(COLUMN_GAP // 2, (x2 - x1) // 2)
        label = "data" if kind == "data" else "approval" if kind == "approval" else f"capability ({severity})"
        color = RISK_COLOR[severity] if kind == "capability" else ""
        style = f' style="stroke:{color}"' if color else ""
        svg_edges.append(
            f'<path class="edge {kind}" data-from="n{edge[0]}" data-to="n{edge[1]}"{style} '
            f'd="M{x1},{y1} C{x1 + bend},{y1} {x2 - bend},{y2} {x2},{y2}" marker-end="url(#arrow)">'
            f'<title>{esc(label)}</title></path>')
        data["edges"].append([f"n{edge[0]}", f"n{edge[1]}", label])
    for key, number in graph.nodes.items():
        step = key[-1]
        node_id = f"n{number}"
        href = source_link(step.file, step.line, scan_root, destination)
        location = f"{step.file}:{step.line}"
        severities = sorted({severity for severity, _, _ in graph.findings[number]}, key=SEVERITY.index)
        top = severities[-1] if severities else "low"
        data["nodes"][node_id] = {
            "label": _visible(step.label), "kind": step.kind, "location": _visible(location), "href": href,
            "paths": [f"{severity} from {_visible(file)}:{line}"
                      for severity, file, line in sorted(graph.findings[number])],
        }
        x, y = position[number]
        svg_nodes.append(
            f'<a class="node {esc(step.kind)}" id="{node_id}" href="{esc(href)}" data-severity="{top}">'
            f'<title>{esc(step.label)} ({esc(location)})</title>'
            f'<rect x="{x}" y="{y}" width="{NODE_WIDTH}" height="{NODE_HEIGHT}" rx="{28 if step.kind in {"invoke", "tool_result"} else 6}"/>'
            f'<text x="{x + 12}" y="{y + 23}" class="label">{esc(_short(step.label))}</text>'
            f'<text x="{x + 12}" y="{y + 42}" class="where">{esc(_short(location, 34))}</text></a>')
        rows.append(f'<tr data-node="{node_id}"><td>{esc(step.label)}</td><td>{esc(step.kind)}</td>'
                    f'<td><a href="{esc(href)}">{esc(location)}</a></td></tr>')

    payload = json.dumps(data, ensure_ascii=True, sort_keys=True).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    partial = ""
    if result.diagnostics:
        partial = (f'<p class="notice">Partial scan: {len(result.diagnostics)} diagnostic'
                   f'{"s" if len(result.diagnostics) != 1 else ""}. Paths outside supported analysis are not shown.</p>')
    graph_body = (
        f'<div class="canvas" role="group" aria-label="Permission paths"><svg viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg">'
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker></defs>'
        + "".join(svg_edges) + "".join(svg_nodes) + "</svg></div>"
    ) if graph.nodes else '<p class="empty">No linked AGT006 paths were found in this scan.</p>'
    table = ('<div class="rows"><table><thead><tr><th>Step</th><th>Kind</th><th>Location</th></tr></thead><tbody>'
             + "".join(rows) + "</tbody></table></div>") if rows else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Agent permission graph</title>
<style>
:root {{ color-scheme:light dark; --bg:#f8fafc; --fg:#0f172a; --muted:#475569; --panel:#ffffff; --line:#cbd5e1; --data:#1d4ed8; --approval:#6d28d9; --focus:#0ea5e9; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#0b1120; --fg:#e2e8f0; --muted:#94a3b8; --panel:#111827; --line:#334155; --data:#60a5fa; --approval:#a78bfa; }} }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:16px; background:var(--bg); color:var(--fg); font:14px/1.5 system-ui, sans-serif; }}
h1 {{ font-size:20px; margin:0 0 4px; }}
.hint, .where, td:nth-child(2) {{ color:var(--muted); }}
.notice {{ border-left:4px solid #a15c07; padding:6px 10px; background:var(--panel); }}
.layout {{ display:grid; gap:16px; grid-template-columns:minmax(0,1fr) 300px; align-items:start; }}
@media (max-width: 1100px) {{ .layout {{ grid-template-columns:minmax(0,1fr); }} }}
.canvas {{ overflow:auto; background:var(--panel); border:1px solid var(--line); border-radius:8px; }}
svg {{ display:block; }}
.node rect {{ fill:var(--panel); stroke:var(--line); stroke-width:1.5; }}
.node[data-severity="high"] rect, .node[data-severity="critical"] rect {{ stroke:#b91c1c; }}
.node.approval rect {{ stroke:var(--approval); stroke-dasharray:4 3; }}
.node text {{ fill:var(--fg); font-size:13px; }}
.node .where {{ fill:var(--muted); font-size:11px; font-family:ui-monospace, monospace; }}
.node:focus {{ outline:none; }} .node:focus rect, .node.selected rect {{ stroke:var(--focus); stroke-width:3; }}
.edge {{ fill:none; stroke-width:2; }} .edge.data {{ stroke:var(--data); }}
.edge.capability {{ stroke-dasharray:6 4; }} .edge.approval {{ stroke:var(--approval); stroke-dasharray:2 3; }}
.dim {{ opacity:.2; }}
aside, table {{ background:var(--panel); border:1px solid var(--line); border-radius:8px; }}
aside {{ padding:12px; }} aside h2 {{ font-size:15px; margin:0 0 8px; }} aside ul {{ padding-left:18px; margin:4px 0; }}
.rows {{ margin-top:16px; overflow-x:auto; }} table {{ width:100%; border-collapse:collapse; }}
th, td {{ text-align:left; padding:6px 10px; border-bottom:1px solid var(--line); vertical-align:top; }}
a {{ color:var(--data); }} tr.selected {{ outline:2px solid var(--focus); }}
</style>
</head>
<body>
<h1>{esc(title)}</h1>
<p class="hint">Select a step to highlight its paths. Each step links to its source location. Data edges are solid, capability edges dashed and approval edges dotted.</p>
{partial}
<div class="layout">
{graph_body}
<aside aria-live="polite"><h2 id="detail-title">No step selected</h2><div id="detail"><p class="hint">Click a step, or focus one with Tab and press Enter.</p></div></aside>
</div>
{table}
<script type="application/json" id="graph-data">{payload}</script>
<script>
(function () {{
  var data = JSON.parse(document.getElementById("graph-data").textContent);
  var edges = data.edges;
  function walk(start, forward) {{
    var seen = {{}}, stack = [start];
    while (stack.length) {{
      var id = stack.pop();
      if (seen[id]) continue;
      seen[id] = true;
      edges.forEach(function (e) {{ if ((forward ? e[0] : e[1]) === id) stack.push(forward ? e[1] : e[0]); }});
    }}
    return seen;
  }}
  function item(text) {{ var li = document.createElement("li"); li.textContent = text; return li; }}
  function select(id) {{
    var node = data.nodes[id];
    if (!node) return;
    var on = Object.assign(walk(id, true), walk(id, false));
    document.querySelectorAll(".node").forEach(function (el) {{
      el.classList.toggle("dim", !on[el.id]); el.classList.toggle("selected", el.id === id);
    }});
    document.querySelectorAll(".edge").forEach(function (el) {{
      el.classList.toggle("dim", !(on[el.dataset.from] && on[el.dataset.to]));
    }});
    document.querySelectorAll("tr[data-node]").forEach(function (el) {{ el.classList.toggle("selected", el.dataset.node === id); }});
    document.getElementById("detail-title").textContent = node.label;
    var box = document.getElementById("detail");
    box.textContent = "";
    var where = document.createElement("p"), link = document.createElement("a");
    link.href = node.href; link.textContent = "Open " + node.location;
    where.appendChild(link); box.appendChild(where);
    var kind = document.createElement("p"); kind.className = "hint"; kind.textContent = "Kind: " + node.kind; box.appendChild(kind);
    var list = document.createElement("ul");
    node.paths.forEach(function (p) {{ list.appendChild(item("AGT006 " + p)); }});
    box.appendChild(list);
  }}
  document.querySelectorAll(".node").forEach(function (el) {{
    el.addEventListener("click", function (event) {{
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault(); select(el.id);
    }});
    el.addEventListener("keydown", function (event) {{
      if (event.key === "Enter" || event.key === " ") {{ event.preventDefault(); select(el.id); }}
    }});
  }});
}})();
</script>
</body>
</html>
"""
