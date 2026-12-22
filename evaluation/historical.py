"""Score the frozen historical review against local, hash-pinned wheels."""

import argparse
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from auditor.scanner import scan
from evaluation.real import checked_source, verify_scope


def evaluate(cache):
    releases = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf8"))
    reports = []
    for release in releases:
        wheel = cache / release["wheel"]
        contents = checked_source(wheel.read_bytes(), release["sha256"], wheel)
        cases = release["cases"]
        files = {case["file"]: case["sha256"] for case in cases}
        with TemporaryDirectory() as directory, ZipFile(BytesIO(contents)) as archive:
            root = Path(directory)
            for name, digest in files.items():
                path = root / name
                if not path.resolve().is_relative_to(root.resolve()):
                    raise ValueError("Invalid historical source path")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(checked_source(archive.read(name), digest, name))
            labels = [dict(case, id=case["file"]) for case in cases]
            verify_scope(root, {"files": files}, labels)
            result = scan(root)
            if result.scanned != len(files):
                raise ValueError(f"Incomplete file inventory for {wheel.name}")
            expected = {(c["rule"], c["file"], c["line"]) for c in cases}
            observed = {(f.rule_id, f.file, f.line) for f in result.findings}
            reports.append({
                "wheel": wheel.name,
                "matched": sorted(expected & observed),
                "missed": sorted(expected - observed),
                "unreviewed": sorted(observed - expected),
                "diagnostics": result.diagnostics,
            })
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path(".uv-cache"))
    args = parser.parse_args()
    reports = evaluate(args.cache)
    print(json.dumps(reports, indent=2))
    if any(report["diagnostics"] for report in reports):
        return 2
    return int(any(report["missed"] for report in reports))


if __name__ == "__main__":
    raise SystemExit(main())
