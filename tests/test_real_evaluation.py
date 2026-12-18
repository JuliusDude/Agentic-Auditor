from hashlib import sha256
from pathlib import Path

import pytest

from auditor.finding import Finding
from evaluation.real import evaluate, load_review, score, validate_labels, verify_scope


def test_labels_point_to_declared_files():
    repos, labels = load_review()
    by_id = {repo["id"]: repo for repo in repos}
    assert len(by_id) == len(repos) == 15
    assert len({item["id"] for item in labels}) == len(labels)
    for item in labels:
        assert item["file"] in by_id[item["repo"]]["files"]
        assert item["expect"] in {"positive", "negative", "unadjudicated"}
        assert item["support"] in {"supported", "unsupported"}


def test_exact_scoring_separates_unreviewed_and_unsupported():
    def label(name, line, expected):
        return {"id": name, "file": "agent.py", "line": line, "rule": "AGT004", "expect": expected,
                "support": "supported"}

    def finding(line):
        return Finding("AGT004", "agent.py", line, "Evidence", "Summary", "Review")

    labels = [label("found", 1, "positive"), label("miss", 2, "positive"),
              label("false", 3, "negative"), label("quiet", 4, "negative"),
              dict(label("unsupported", 5, "positive"), support="unsupported")]
    reviews, unmatched = score(labels, [finding(1), finding(3), finding(5), finding(6)])
    assert [review["outcome"] for review in reviews] == ["TP", "FN", "FP", "TN", "unsupported"]
    assert [item["line"] for item in unmatched] == [5, 6]


def test_source_verification_rejects_changed_or_extra_files(tmp_path):
    data = b"model = 'example'\n"
    path = tmp_path / "agent.py"
    path.write_bytes(data)
    repo = {"files": {"agent.py": sha256(data).hexdigest()}}
    label = {"id": "anchor", "file": "agent.py", "line": 1, "anchor": "model ="}
    verify_scope(tmp_path, repo, [label])
    path.write_bytes(b"model = 'modified'\n")
    with pytest.raises(ValueError, match="digest mismatch"):
        verify_scope(tmp_path, repo, [label])
    path.write_bytes(data)
    (tmp_path / "other.py").touch()
    with pytest.raises(ValueError, match="inventory mismatch"):
        verify_scope(tmp_path, repo, [label])


def test_pinned_deep_agents_destination_is_reported():
    cache = Path(__file__).resolve().parents[1] / ".uv-cache" / "real-repos"
    if not (cache / "deepagents").is_dir():
        pytest.skip("Pinned source cache is optional; populate it with python -m evaluation.real --fetch")
    repos, labels = load_review()
    repo = next(item for item in repos if item["id"] == "deepagents")
    report, = evaluate(cache, [repo], labels, timings=False)["repositories"]
    assert next(label["outcome"] for label in report["labels"] if label["id"] == "da-result-url") == "TP"
    assert report["exit_code"] == 2
    assert "agent.py:54: unsupported agent SDK entry point: deepagents.create_deep_agent" in report["diagnostics"]
    assert not report["unadjudicated"]


def test_support_is_independent_of_classification():
    entry = {"id": "flow", "file": "bot.py", "line": 3, "rule": "AGT006",
             "expect": "positive", "support": "unsupported"}
    assert score([entry], [])[0][0]["outcome"] == "unsupported"
    entry["support"] = "supported"
    assert score([entry], [])[0][0]["outcome"] == "FN"
    assert entry["expect"] == "positive"
    entry["expect"] = "unadjudicated"
    assert score([entry], [])[0][0]["outcome"] == "unadjudicated"


@pytest.mark.parametrize("change", [{"id": "other"}, {"line": 100}])
def test_duplicate_location_or_identifier_rejected(change):
    repos, labels = load_review()
    with pytest.raises(ValueError, match="Duplicate"):
        validate_labels(repos, [*labels, dict(labels[0], **change)])
