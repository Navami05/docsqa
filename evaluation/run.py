import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np

from app.config import settings
from app.services import embeddings
from app.services.chunking import chunk_text
from evaluation.metrics import first_hit_rank, rrf_fuse, summarize, threshold_sweep

CORPUS = Path("data/corpus")
CACHE = Path("data/eval_cache")
QUESTIONS = Path("evaluation/questions.json")
RESULTS = Path("evaluation/results.jsonl")


def tokenize(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def load_corpus() -> dict[str, str]:
    return {
        p.relative_to(CORPUS).as_posix(): p.read_text(encoding="utf-8", errors="ignore")
        for p in sorted(CORPUS.rglob("*.md"))
    }


def build_chunks(docs, size: int, overlap: int, min_chars: int):
    chunks = []
    for name, text in docs.items():
        for piece in chunk_text(text, size, overlap):
            if len(piece) >= min_chars:
                chunks.append((name, piece))
    return chunks


def embed_cached(texts: list[str], model: str) -> np.ndarray:
    CACHE.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1((model + "\x00" + "\x00".join(texts)).encode("utf-8"))
    path = CACHE / f"{digest.hexdigest()[:16]}.npy"
    if path.exists():
        return np.load(path)

    print(f"Embedding {len(texts)} chunks (first run for this setting; a few minutes)...")
    parts = []
    for i in range(0, len(texts), 256):
        parts.append(np.array(embeddings.embed_texts(texts[i : i + 256]), dtype="float32"))
        print(f"  {min(i + 256, len(texts))}/{len(texts)}", end="\r")
    print()
    matrix = np.vstack(parts)
    np.save(path, matrix)
    return matrix


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--name", required=True, help="label for this experiment")
    p.add_argument("--chunk-size", type=int, default=800)
    p.add_argument("--overlap", type=int, default=150)
    p.add_argument("--min-chars", type=int, default=0, help="drop chunks shorter than this")
    p.add_argument("--hybrid", action="store_true", help="BM25 + vector with RRF")
    p.add_argument("--exclude", nargs="*", default=[], help="skip corpus files whose path contains any of these")
    p.add_argument("--model", default=settings.embedding_model)
    p.add_argument("--show-misses", action="store_true")
    args = p.parse_args()

    settings.embedding_model = args.model
    embeddings._model.cache_clear()

    docs = load_corpus()
    docs = {k: v for k, v in docs.items() if not any(x in k for x in args.exclude)}
    spec = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    answerable, unanswerable = spec["answerable"], spec["unanswerable"]

    needed = {f for item in answerable for f in item["expected"]}
    missing = sorted(needed - set(docs))
    if missing:
        print("These expected files are not in data/corpus. Fix questions.json:")
        for name in missing:
            print("  -", name)
        raise SystemExit(1)

    chunks = build_chunks(docs, args.chunk_size, args.overlap, args.min_chars)
    files = [f for f, _ in chunks]
    texts = [t for _, t in chunks]
    matrix = embed_cached(texts, args.model)

    questions = [a["question"] for a in answerable] + unanswerable
    qvecs = np.array(embeddings.embed_texts(questions), dtype="float32")
    sims = qvecs @ matrix.T  # vectors are normalised, so this is cosine similarity

    bm25 = None
    if args.hybrid:
        from rank_bm25 import BM25Okapi

        bm25 = BM25Okapi([tokenize(t) for t in texts])

    def ranking(i: int) -> list[int]:
        vector_rank = np.argsort(-sims[i])[:50].tolist()
        if bm25 is None:
            return vector_rank
        keyword_rank = np.argsort(-bm25.get_scores(tokenize(questions[i])))[:50].tolist()
        return rrf_fuse([vector_rank, keyword_rank])

    ranks = []
    for i, item in enumerate(answerable):
        retrieved = [files[j] for j in ranking(i)[:10]]
        expected = set(item["expected"])
        rank = first_hit_rank(retrieved, expected)
        ranks.append(rank)
        if args.show_misses and not (rank and rank <= 5):
            print(f"MISS: {item['question']}")
            print(f"   expected: {sorted(expected)}")
            print(f"   got:      {retrieved[:3]}")

    summary = summarize(ranks)

    n = len(answerable)
    answerable_top = [float(sims[i].max()) for i in range(n)]
    unanswerable_top = [float(sims[i].max()) for i in range(n, len(questions))]
    thresholds = [round(0.2 + 0.05 * i, 2) for i in range(11)]
    sweep = threshold_sweep(answerable_top, unanswerable_top, thresholds)
    best = max(sweep, key=lambda row: row["balanced"])

    result = {
        "name": args.name,
        "chunk_size": args.chunk_size,
        "overlap": args.overlap,
        "min_chars": args.min_chars,
        "hybrid": args.hybrid,
        "model": args.model,
        "num_chunks": len(chunks),
        "n_questions": n,
        **{k: round(v, 4) for k, v in summary.items()},
        "best_threshold": best["threshold"],
        "best_balanced": round(best["balanced"], 4),
    }
    RESULTS.parent.mkdir(exist_ok=True)
    with RESULTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(result) + "\n")

    print(
        f"\n{args.name}: {len(chunks)} chunks | hit@1 {summary['hit@1']:.0%} | "
        f"hit@3 {summary['hit@3']:.0%} | hit@5 {summary['hit@5']:.0%} | MRR {summary['mrr']:.2f}"
    )
    print("\nmin_score  answerable kept  off-topic rejected  balanced")
    for row in sweep:
        mark = "  <-- best" if row is best else ""
        print(
            f"  {row['threshold']:.2f}        {row['answerable_kept']:>5.0%}"
            f"            {row['unanswerable_rejected']:>5.0%}          {row['balanced']:>5.0%}{mark}"
        )


if __name__ == "__main__":
    main()