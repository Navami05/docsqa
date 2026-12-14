import pytest

from evaluation.metrics import first_hit_rank, rrf_fuse, summarize, threshold_sweep


def test_first_hit_rank_finds_position():
    assert first_hit_rank(["a", "b", "c"], {"c"}) == 3


def test_first_hit_rank_none_when_absent():
    assert first_hit_rank(["a", "b"], {"z"}) is None


def test_summarize_computes_hit_rates_and_mrr():
    s = summarize([1, 3, None, 6], ks=(1, 3, 5), cutoff=10)
    assert s["hit@1"] == 0.25
    assert s["hit@3"] == 0.5
    assert s["hit@5"] == 0.5
    assert s["mrr"] == pytest.approx((1 + 1 / 3 + 1 / 6) / 4)


def test_rrf_rewards_items_found_by_both_rankings():
    assert rrf_fuse([[10, 20], [20, 30]]) == [20, 10, 30]


def test_threshold_sweep_trade_off():
    rows = threshold_sweep([0.7, 0.5], [0.2, 0.45], [0.4, 0.6])
    low, high = rows
    assert low["answerable_kept"] == 1.0 and low["unanswerable_rejected"] == 0.5
    assert high["answerable_kept"] == 0.5 and high["unanswerable_rejected"] == 1.0