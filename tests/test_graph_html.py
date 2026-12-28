import html
import json
from pathlib import Path
import re
import shutil

from auditor.cli import main
from auditor.finding import Finding, ScanResult, Step
from auditor.graph import build_graph, render_graph, render_graph_html, source_link
from auditor.scanner import scan


DEMO = Path(__file__).parents[1] / "demo"
NODE = re.compile(r'<a class="node [^"]*" id="(n\d+)" href="([^"]*)"')


def _links(page):
    return {node: html.unescape(href) for node, href in NODE.findall(page)}


def _data(page):
    raw = page.split('<script type="application/json" id="graph-data">', 1)[1].split("</script>", 1)[0]
    return json.loads(raw)


def test_every_node_links_to_its_trace_location(tmp_path):
    target = tmp_path / "project"
    shutil.copytree(DEMO, target)
    destination = tmp_path / "out" / "graph.html"
    destination.parent.mkdir()
    result = scan(target)
    page = render_graph_html(result, scan_root=target, destination=destination)
    graph = build_graph(result)
    links = _links(page)
    assert len(links) == len(graph.nodes) > 0
    for key, number in graph.nodes.items():
        step = key[-1]
        href = links[f"n{number}"]
        path, line = href.split("#L")
        assert not path.startswith(("/", "file:"))
        resolved = (destination.parent / path).resolve()
        assert resolved == (target / step.file).resolve()
        assert int(line) == step.line
        assert resolved.read_text(encoding="utf-8").splitlines()[step.line - 1].strip()
        assert _data(page)["nodes"][f"n{number}"]["href"] == href


def test_links_point_at_the_expected_demo_lines(tmp_path):
    target = tmp_path / "victim_agent"
    shutil.copytree(DEMO / "victim_agent", target)
    destination = tmp_path / "graph.html"
    lines = (target / "support.py").read_text(encoding="utf-8").splitlines()
    page = render_graph_html(scan(target), scan_root=target, destination=destination)
    expected = {"External page text": "requests.get(", "Message content": "Summarize the support ticket",
                "Input to support_agent": "support_agent.invoke(", "support_agent has send_email": "tools=[send_email]",
                "Outbound send": "outbox.send("}
    nodes = _data(page)["nodes"]
    assert {node["label"] for node in nodes.values()} == set(expected)
    for node in nodes.values():
        path, line = node["href"].split("#L")
        assert path == "victim_agent/support.py"
        assert expected[node["label"]] in lines[int(line) - 1]


def test_source_link_falls_back_to_file_uri_across_drives(monkeypatch, tmp_path):
    def other_drive(*args):
        raise ValueError("path is on mount 'C:', start on mount 'F:'")
    monkeypatch.setattr("auditor.graph.os.path.relpath", other_drive)
    link = source_link("pkg/a b.py", 7, tmp_path, tmp_path / "graph.html")
    assert link == (tmp_path / "pkg" / "a b.py").resolve().as_uri() + "#L7"
    assert source_link("pkg/a b.py", 7) == "pkg/a%20b.py#L7"


def test_page_is_inert_offline_and_deterministic():
    filename = 'odd"<b>.py\x1b'
    trace = (Step("source", filename, 2, "</script><script>alert(1)</script>"),
             Step("invoke", filename, 3, "Agent & <i>"),
             Step("registration", filename, 1, "Tool"),
             Step("approval", filename, 5, "Recognized approval guard"),
             Step("operation", filename, 4, "Operation"))
    result = ScanResult(findings=[Finding("AGT006", filename, 3, "Evidence", "Details", "Review", trace=trace)])
    page = render_graph_html(result)
    assert page == render_graph_html(result)
    assert page.count("<script") == 2 and page.count("</script>") == 2
    assert "<b>" not in page and "<i>" not in page and chr(27) not in page
    assert not re.search(r'(src|href)="(https?:)?//', page)
    assert "default-src 'none'" in page
    data = _data(page)
    assert data["nodes"]["n0"]["label"] == "</script><script>alert(1)</script>"
    assert [edge[2] for edge in data["edges"]] == ["data", "capability (high)", "approval", "capability (high)"]
    assert 'class="edge approval"' in page and 'class="node approval"' in page


def test_empty_and_partial_pages(tmp_path):
    empty = render_graph_html(ScanResult())
    assert "no linked paths found" in empty and 'class="node' not in empty
    target = tmp_path / "partial"
    shutil.copytree(DEMO / "victim_agent", target)
    (target / "invalid.py").write_text("if (")
    page = tmp_path / "graph.html"
    assert main(["scan", str(target), "--graph-html", str(page)]) == 2
    text = page.read_text(encoding="utf-8")
    assert "partial scan" in text and "Partial scan: 1 diagnostic." in text
    assert len(NODE.findall(text)) == len(build_graph(scan(target)).nodes)


def test_cli_writes_a_new_page_and_keeps_dot_unchanged(tmp_path, capsys):
    target = tmp_path / "victim_agent"
    shutil.copytree(DEMO / "victim_agent", target)
    page, dot = tmp_path / "graph.html", tmp_path / "graph.dot"
    assert main(["scan", str(target), "--graph-html", str(page), "--graph", str(dot)]) == 1
    assert dot.read_text(encoding="utf-8") == render_graph(scan(target))
    assert page.read_text(encoding="utf-8") == render_graph_html(scan(target), scan_root=target, destination=page)
    capsys.readouterr()
    assert main(["scan", str(target), "--graph-html", str(page)]) == 2
    assert "Unable to create graph page" in capsys.readouterr().err


def test_published_sample_matches_the_renderer():
    sample = Path(__file__).parents[1] / "docs" / "demo-permissions.html"
    expected = render_graph_html(scan(DEMO / "victim_agent"), scan_root=DEMO / "victim_agent", destination=sample)
    assert sample.read_text(encoding="utf-8") == expected
