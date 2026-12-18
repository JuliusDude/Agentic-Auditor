"""Shared agent scenarios. Each renderer preserves the numbered source slots."""

from dataclasses import dataclass

import pytest


@dataclass(frozen=True)
class Expected:
    rule: str
    file: str
    line: int
    trace: tuple[str, ...]


@dataclass(frozen=True)
class Scenario:
    name: str
    actions: tuple[str, ...]
    findings: tuple[Expected, ...]
    status: int
    diagnostic: str = ""


READ = Expected("AGT003", "tools.py", 3, ())
FLOW = Expected("AGT006", "agent.py", 6, ("source", "message", "invoke", "registration", "operation"))
CASES = (
    Scenario("imported-alias", ("register", "other", "send"), (READ, FLOW), 1),
    Scenario("async", ("register", "other", "await"), (READ, FLOW), 1),
    Scenario("isolated", ("register", "other", "send-other"), (READ,), 1),
    Scenario("reassigned", ("register", "reset", "send"), (READ,), 1),
    Scenario("mutated", ("list", "append", "register-list"), (), 2, "unresolved agent or tool list"),
    Scenario("no-tools", ("reset", "other", "send"), (), 0),
)


def test_contract():
    assert len({case.name for case in CASES}) == len(CASES)
    for case in CASES:
        assert len(case.actions) == 3
        assert case.status == (2 if case.diagnostic else int(bool(case.findings)))
        for finding in case.findings:
            assert finding.rule and finding.file and finding.line > 0
            assert bool(finding.trace) == (finding.rule == "AGT006")
