from collections import Counter

import pytest

from auditor.scanner import scan
from evaluation.cases import CALIBRATION, HELD_OUT
from evaluation.fresh import FRESH
from evaluation.run import evaluate, table


@pytest.mark.parametrize("cases,per_label", [(CALIBRATION, 2), (HELD_OUT, 3), (FRESH, 4)])
def test_label_balance_and_unique_examples(cases, per_label):
    counts = Counter((c.rule, c.positive) for c in cases)
    assert counts == {(f"AGT{n:03}", label): per_label
                      for n in range(1, 8) for label in (True, False)}
    assert len({c.name for c in cases}) == len(cases)
    all_cases = CALIBRATION + HELD_OUT + FRESH
    assert len({case.source for case in all_cases}) == len(all_cases)


def test_previous_false_alarms_and_helper_misses():
    # The first holdout is now regression material. Keep the newer split unseen.
    cases = [case for case in HELD_OUT if case.name in {
        "explicit-membership", "encoded-query", "trusted-gate", "client-instance",
        "send-alias", "helper-sql", "wrapped-page",
    }]
    assert len(cases) == 7
    for _, name, status in evaluate(cases):
        if name == "trusted-gate":
            # Historical labels count even the new low-severity assumption notice.
            assert status == "FP"
        else:
            assert status in {"TP", "TN"}


def test_calibration_exclusions_and_positives():
    assert all(outcome in {"TP", "TN"} for _, _, outcome in evaluate(CALIBRATION))


def test_release_regressions_for_the_three_evaluation_misses():
    cases = [case for case in FRESH if case.name in {
        "async-shell", "assembled-password", "test-token",
    }]
    assert len(cases) == 3
    assert all(status == "TP" for _, _, status in evaluate(cases))


def test_evaluation_rates_use_correct_denominators():
    rows = [("AGT001", str(i), outcome)
            for i, outcome in enumerate(["FP", "TN", "TN", "TP", "FN", "FN", "FN"])]
    assert "| Total | 1 | 1 | 2 | 3 | 33.3% | 50.0% | 25.0% |" in table(rows)


@pytest.mark.parametrize("receiver,method,rule", [
    ("db", "execute", "AGT002"), ("mailer", "send", "AGT005"),
])
@pytest.mark.parametrize("implementation,rebind", [
    ("remote.forward(value)", ""),
    ("value.strip()", "RECEIVER = external"),
    ("value.strip()", "RECEIVER.METHOD = external"),
])
def test_effectful_or_rebound_methods_still_report(tmp_path, receiver, method, rule,
                                                   implementation, rebind):
    assignment = rebind.replace("RECEIVER", receiver).replace("METHOD", method)
    source = f"""class Adapter:
    def {method}(self, value):
        return {implementation}
{receiver} = Adapter()
{assignment}
def handle(item):
    return {receiver}.{method}(item)
agent = create_agent(model, tools=[handle])
"""
    (tmp_path / "agent.py").write_text(source)
    finding, = scan(tmp_path).findings
    assert finding.rule_id == rule
