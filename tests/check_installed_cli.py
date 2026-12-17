"""Exercise the installed entry point from outside the checkout."""

import json
import os
from pathlib import Path
import subprocess
import sysconfig
from tempfile import TemporaryDirectory


def main():
    scripts = Path(sysconfig.get_path("scripts"))
    executable = scripts / ("agent-auditor.exe" if os.name == "nt" else "agent-auditor")
    fixture = Path(__file__).resolve().parents[1] / "demo/victim_agent"
    with TemporaryDirectory(prefix="installed auditor ") as directory:
        working_dir = Path(directory)
        report = working_dir / "scan.sarif"
        run = subprocess.run(
            [executable, "scan", fixture, "--sarif", report, "--fail-on", "high"],
            cwd=working_dir, capture_output=True, text=True, encoding="utf-8",
        )
        if run.returncode != 1:
            raise SystemExit(f"Unexpected scan status {run.returncode}\n{run.stdout}\n{run.stderr}")
        findings = json.loads(report.read_text(encoding="utf-8"))["runs"][0]["results"]
        expected = {"AGT005", "AGT006", "AGT007"}
        if {finding["ruleId"] for finding in findings} != expected:
            raise SystemExit("Unexpected installed CLI SARIF results")
    print("Wheel-installed CLI passed from outside the checkout.")


if __name__ == "__main__":
    main()
