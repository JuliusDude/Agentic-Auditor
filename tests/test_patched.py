import pytest

from evaluation.patched import inputs, metrics


def test_frozen_support_sets():
    revisions, releases, labels = inputs()
    assert len(releases) == 2
    assert len(labels) == 17
    assert [sum(x["scope"] in scopes for x in labels) for scopes in revisions.values()] == [0, 10, 10]


def test_accuracy_excludes_unsupported_and_handles_empty_denominators():
    assert metrics([])["coverage"] is None
    outside = {"outcome": "unsupported"}
    assert metrics([outside])["accuracy"] is None
    result = metrics([outside, *({"outcome": x} for x in ["TP", "TN", "TN", "FP", "FN"])])
    assert result["accuracy"] == 0.6
    assert result["coverage"] == pytest.approx(5 / 6)
    assert result["precision"] == result["recall"] == 0.5


def test_cached_comparison(tmp_path):
    from evaluation.patched import ROOT, compare

    _, releases, _ = inputs()
    cache = ROOT / ".uv-cache"
    if not all((cache / r["wheel"]).exists() for r in releases):
        pytest.skip("Optional offline wheels required")
    first, second, last = compare(cache).values()
    assert first["overall"]["accuracy"] is None
    assert second == last
    assert last["overall"]["supported"] == 10
    assert len(last["unreviewed"]) == 9
    assert last["rules"]["AGT003"]["accuracy"] is None
    assert last["rules"]["AGT009"]["coverage"] is None
