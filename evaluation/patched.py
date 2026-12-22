"""Compare frozen scanner revisions without importing benchmark packages."""

import argparse
import json
import subprocess
import sys
from collections import Counter
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile

from evaluation.real import checked_source, score, verify_scope


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evaluation"
RULES = [f"AGT{i:03}" for i in range(1, 10)]
WORKER = """
import json, sys
sys.path.insert(0, sys.argv[1])
from auditor.scanner import scan
from pathlib import Path
import auditor.scanner
if not Path(auditor.scanner.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve()):
    raise RuntimeError("Scanner revision mismatch")
result = scan(Path(sys.argv[2]))
print(json.dumps(dict(scanned=result.scanned, diagnostics=result.diagnostics,
                     findings=[dict(rule_id=f.rule_id, file=f.file, line=f.line)
                               for f in result.findings])))
"""


def metrics(rows):
    counts = Counter(row["outcome"] for row in rows)
    tp, tn, fp, fn = (counts[k] for k in ("TP", "TN", "FP", "FN"))
    supported = tp + tn + fp + fn

    def ratio(n, d):
        return round(n / d, 6) if d else None

    return dict(total=len(rows), supported=supported, unsupported=counts["unsupported"],
                TP=tp, TN=tn, FP=fp, FN=fn, coverage=ratio(supported, len(rows)),
                accuracy=ratio(tp + tn, supported), precision=ratio(tp, tp + fp),
                recall=ratio(tp, tp + fn))


def inputs():
    protocol = json.loads((DATA / "patched_protocol.json").read_text(encoding="utf8"))

    def frozen(name):
        raw = (DATA / name).read_text(encoding="utf8").encode()
        return json.loads(checked_source(raw, protocol["digests"][name], name))

    releases = frozen("patched.json")
    labels = frozen("patched_labels.json")
    keys = {(x["rule"], x["file"], x["line"]) for x in labels}
    if len(keys) != len(labels) or len({x["id"] for x in labels}) != len(labels):
        raise ValueError("Duplicate observation")
    if any(sum(x["file"] in r["files"] for r in releases) != 1 or x["rule"] not in RULES
           or x["expect"] not in {"positive", "negative"} for x in labels):
        raise ValueError("Invalid observation")
    return protocol["revisions"], releases, labels


def materialize(release, labels, cache, root):
    path = cache / release["wheel"]
    raw = checked_source(path.read_bytes(), release["sha256"], path)
    with ZipFile(BytesIO(raw)) as wheel:
        metadata, = [n for n in wheel.namelist() if n.endswith(".dist-info/METADATA")]
        headers = wheel.read(metadata).decode().split("\n\n", 1)[0].splitlines()
        for key in ("name", "version", "license"):
            expected = release["package" if key == "name" else key]
            if f"{key.title()}: {expected}" not in headers:
                raise ValueError(f"Incorrect wheel {key}")
        for name, digest in release["files"].items():
            dest = root / name
            if not dest.resolve().is_relative_to(root.resolve()):
                raise ValueError("Invalid source path")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(checked_source(wheel.read(name), digest, name))
    verify_scope(root, release, labels)


def compare(cache):
    revisions, releases, labels = inputs()
    reports = {}
    with TemporaryDirectory() as temp:
        scopes = []
        for release in releases:
            root = Path(temp) / release["package"]
            subset = [x for x in labels if x["file"] in release["files"]]
            materialize(release, subset, cache, root)
            scopes.append((root, release, subset))
        for revision, supported in revisions.items():
            code = Path(temp) / revision
            raw = subprocess.check_output(["git", "archive", "--format=zip", revision, "auditor"], cwd=ROOT)
            with ZipFile(BytesIO(raw)) as snapshot:
                snapshot.extractall(code)
            rows, unreviewed = [], []
            for root, release, subset in scopes:
                result = json.loads(subprocess.check_output(
                    [sys.executable, "-I", "-c", WORKER, str(code), str(root)], cwd=code))
                if result["diagnostics"] or result["scanned"] != len(release["files"]):
                    raise ValueError(f"Incomplete scan at {revision}: {result['diagnostics']}")
                cases = [dict(x, support="supported" if x["scope"] in supported else "unsupported")
                         for x in subset]
                reviews, extra = score(cases, [SimpleNamespace(**f) for f in result["findings"]])
                rows.extend(reviews)
                unreviewed.extend(extra)
            reports[revision] = dict(overall=metrics(rows), observations=rows, unreviewed=unreviewed,
                                     rules={r: metrics([x for x in rows if x["rule"] == r]) for r in RULES})
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path(".uv-cache"))
    args = parser.parse_args()
    print(json.dumps(compare(args.cache), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
