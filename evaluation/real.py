"""Run the pinned public repository evaluation using local source snapshots."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from urllib.parse import quote
from urllib.request import urlopen

from auditor.scanner import scan


HERE = Path(__file__).parent
RULES = [f"AGT{number:03}" for number in range(1, 10)]


def load_review():
    repos = json.loads((HERE / "real_repositories.json").read_text(encoding="utf-8"))
    labels = json.loads((HERE / "real_labels.json").read_text(encoding="utf-8"))
    validate_labels(repos, labels)
    return repos, labels


def validate_labels(repos, labels):
    files = {repo["id"]: repo["files"] for repo in repos}
    identifiers = set()
    locations = set()
    for item in labels:
        key = (item["repo"], item["rule"], item["file"], item["line"])
        if item["id"] in identifiers or key in locations:
            raise ValueError(f"Duplicate review label: {item['id']}")
        if (item["file"] not in files.get(item["repo"], {})
                or not item["anchor"].strip() or item["line"] < 1
                or item["expect"] not in {"positive", "negative", "unadjudicated"}
                or item["support"] not in {"supported", "unsupported"}):
            raise ValueError(f"Invalid review label: {item['id']}")
        identifiers.add(item["id"])
        locations.add(key)


def checked_source(data, digest, path):
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Source digest mismatch for {path}")
    return data


def fetch_sources(cache, repos):
    for repo in repos:
        prefix = f"https://raw.githubusercontent.com/{repo['repo']}/{repo['revision']}/"
        for file, digest in repo["files"].items():
            destination = cache / repo["id"] / file
            if destination.is_file():
                checked_source(destination.read_bytes(), digest, destination)
                continue
            url = prefix + quote(f"{repo['scope']}/{file}")
            with urlopen(url, timeout=20) as response:
                data = checked_source(response.read(1024 * 1024 + 1), digest, url)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)


def verify_scope(root, repo, labels):
    paths = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if paths != repo["files"].keys():
        raise ValueError(f"Source inventory mismatch in {root}")
    for file, digest in repo["files"].items():
        checked_source((root / file).read_bytes(), digest, root / file)
    for label in labels:
        lines = (root / label["file"]).read_text(encoding="utf-8").splitlines()
        if not 1 <= label["line"] <= len(lines) or label["anchor"] not in lines[label["line"] - 1]:
            raise ValueError(f"Source anchor mismatch for {label['id']}")


def score(labels, findings):
    observed = {(finding.rule_id, finding.file, finding.line) for finding in findings}
    reviewed = set()
    reviews = []
    for item in labels:
        location = (item["rule"], item["file"], item["line"])
        reviewed.add(location)
        match = location in observed
        if item["support"] == "unsupported" or item["expect"] == "unadjudicated":
            status = "unsupported" if item["support"] == "unsupported" else "unadjudicated"
            if match:
                # An alert at a coverage observation still needs adjudication.
                reviewed.discard(location)
        elif item["expect"] == "positive":
            status = "TP" if match else "FN"
        else:
            status = "FP" if match else "TN"
        reviews.append({"id": item["id"], "rule": item["rule"], "outcome": status})
    unmatched = [{"rule": r, "file": f, "line": n} for r, f, n in sorted(observed - reviewed)]
    return reviews, unmatched


def evaluate(cache, repos, labels, *, timings=True):
    reports = []
    counts = {rule: Counter({key: 0 for key in ("TP", "FP", "TN", "FN", "unsupported")})
              for rule in RULES}
    for repo in repos:
        selected = [label for label in labels if label["repo"] == repo["id"]]
        root = cache / repo["id"]
        verify_scope(root, repo, selected)
        start = perf_counter()
        result = scan(root)
        elapsed = perf_counter() - start
        if result.scanned != len(repo["files"]):
            raise ValueError(f"Scan did not read every pinned file in {repo['id']}")
        reviews, unmatched = score(selected, result.findings)
        for review in reviews:
            counts[review["rule"]][review["outcome"]] += 1
        report = {"repo": repo["id"], "files": result.scanned,
                  "exit_code": result.exit_code, "diagnostics": result.diagnostics,
                  "labels": reviews, "unadjudicated": unmatched}
        if timings:
            report["scan_seconds"] = round(elapsed, 4)
        reports.append(report)
    return {"per_rule": counts, "repositories": reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path(".uv-cache/real-repos"))
    parser.add_argument("--fetch", action="store_true", help="Download missing pinned source files")
    parser.add_argument("--omit-timing", action="store_true", help="Omit timing for stable output comparisons")
    args = parser.parse_args()
    repos, labels = load_review()
    try:
        if args.fetch:
            fetch_sources(args.cache, repos)
        results = evaluate(args.cache, repos, labels, timings=not args.omit_timing)
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
