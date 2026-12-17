from hashlib import sha256

import pytest

from auditor.finding import Finding
from evaluation.real import load_review, score, verify_scope


def test_labels_point_to_declared_files():
    repos, labels = load_review()
    by_id = {repo["id"]: repo for repo in repos}
    assert len(by_id) == 5
    assert len({item["id"] for item in labels}) == len(labels)
    for item in labels:
        assert item["file"] in by_id[item["repo"]]["files"]
        assert item["expect"] in {"positive", "negative", "unsupported"}


def test_exact_scoring_separates_unreviewed_and_unsupported():
    def label(name, line, expected):
        return {"id": name, "file": "agent.py", "line": line, "rule": "AGT004", "expect": expected}

    def finding(line):
        return Finding("AGT004", "agent.py", line, "Evidence", "Summary", "Review")

    labels = [label("found", 1, "positive"), label("miss", 2, "positive"),
              label("false", 3, "negative"), label("quiet", 4, "negative"),
              label("unsupported", 5, "unsupported")]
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
