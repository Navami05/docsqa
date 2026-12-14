from collections import defaultdict


def first_hit_rank(ranked_files: list[str], expected: set[str]) -> int | None:
    """1-based rank of the first retrieved chunk whose file is expected, else None."""
    for position, name in enumerate(ranked_files, start=1):
        if name in expected:
            return position
    return None


def summarize(ranks: list[int | None], ks=(1, 3, 5), cutoff: int = 10) -> dict:
    n = len(ranks)
    out = {
        f"hit@{k}": sum(1 for r in ranks if r is not None and r <= k) / n for k in ks
    }
    out["mrr"] = sum(1 / r for r in ranks if r is not None and r <= cutoff) / n
    return out


def rrf_fuse(rankings: list[list[int]], k: int = 60, top: int = 50) -> list[int]:
    """Reciprocal Rank Fusion: merge several ranked lists into one."""
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for position, item in enumerate(ranking, start=1):
            scores[item] += 1.0 / (k + position)
    ordered = sorted(scores.items(), key=lambda kv: -kv[1])
    return [item for item, _ in ordered[:top]]


def threshold_sweep(answerable_top, unanswerable_top, thresholds):
    """For each cutoff, how many answerable questions are kept and off-topic ones rejected."""
    rows = []
    for t in thresholds:
        kept = sum(1 for s in answerable_top if s >= t) / len(answerable_top)
        rejected = sum(1 for s in unanswerable_top if s < t) / len(unanswerable_top)
        rows.append(
            {
                "threshold": t,
                "answerable_kept": kept,
                "unanswerable_rejected": rejected,
                "balanced": (kept + rejected) / 2,
            }
        )
    return rows