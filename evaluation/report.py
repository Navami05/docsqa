import json
from pathlib import Path

rows = {}
for line in Path("evaluation/results.jsonl").read_text(encoding="utf-8").splitlines():
    if line.strip():
        row = json.loads(line)
        rows[row["name"]] = row  # a later run with the same name replaces the earlier one

print("| Experiment | Chunks | hit@1 | hit@5 | MRR | best min_score | refusal balanced acc. |")
print("|---|---|---|---|---|---|---|")
for r in rows.values():
    print(
        f"| {r['name']} | {r['num_chunks']} | {r['hit@1']:.0%} | {r['hit@5']:.0%} | "
        f"{r['mrr']:.2f} | {r['best_threshold']} | {r['best_balanced']:.0%} |"
    )