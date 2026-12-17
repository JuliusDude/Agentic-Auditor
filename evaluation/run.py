"""Run with python -m evaluation.run [calibration|held-out|fresh|all]."""

import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from auditor.scanner import scan
from .cases import CALIBRATION, HELD_OUT, Case
from .fresh import FRESH


def evaluate(cases: list[Case]):
    rows = []
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for case in cases:
            (root / "agent.py").write_text(case.source, encoding="utf-8")
            result = scan(root)
            if result.diagnostics or result.scanned != 1:
                raise RuntimeError(f"Incomplete evaluation for {case.name}: {result.diagnostics}")
            observed = any(f.rule_id == case.rule for f in result.findings)
            outcome = ("T" if observed == case.positive else "F") + ("P" if observed else "N")
            rows.append((case.rule, case.name, outcome))
    return rows


def table(rows):
    lines = ["| Rule | TP | FP | TN | FN | False positive rate | Precision | Recall |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]

    def rate(n, total):
        return f"{n / total:.1%}" if total else "n/a"

    for label in sorted({r for r, _, _ in rows}) + ["Total"]:
        counts = Counter(status for rule, _, status in rows if rule == label or label == "Total")
        tp, fp, tn, fn = (counts[key] for key in ("TP", "FP", "TN", "FN"))
        lines.append(f"| {label} | {tp} | {fp} | {tn} | {fn} | {rate(fp, fp + tn)} "
                     f"| {rate(tp, tp + fp)} | {rate(tp, tp + fn)} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    splits = {"calibration": CALIBRATION, "held-out": HELD_OUT, "fresh": FRESH}
    parser.add_argument("split", nargs="?", default="all", choices=["all", *splits])
    args = parser.parse_args()
    for split, cases in splits.items():
        if args.split in ("all", split):
            rows = evaluate(cases)
            print(f"## {split} ({len(rows)} examples)\n")
            print(table(rows))
            for rule, name, outcome in rows:
                if outcome.startswith("F"):
                    print(f"\n- {rule} {outcome} `{name}`")
            print()


if __name__ == "__main__":
    main()
