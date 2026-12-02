"""Final Arabic test of model 1 on the frozen Egyptian complaints (data/eval/complaints_ar.csv).

Refuses to run if the file's SHA-256 differs from data/eval/FROZEN.json. Writes the result into the model card;
nothing here feeds back into training or settings.

    .venv/Scripts/python.exe experiments/eval_complaint_ar.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.complaint import ComplaintModel, EmbeddingComplaintModel  # noqa: E402

EVAL = ROOT / "data/eval/complaints_ar.csv"
FROZEN = json.loads((ROOT / "data/eval/FROZEN.json").read_text(encoding="utf-8"))["complaints_ar.csv"]


def score(top_fn, rows, label_map) -> dict:
    hits1 = hits3 = 0
    per: dict[str, list[int]] = {}
    misses = []
    for r in rows:
        truth = label_map.get(r["system"], r["system"])
        ranked = [s for s, _ in top_fn(r["text"], 3)]
        hits1 += ranked[0] == truth
        hits3 += truth in ranked
        per.setdefault(truth, [0, 0])[0] += ranked[0] == truth
        per[truth][1] += 1
        if ranked[0] != truth:
            misses.append({"id": r["id"], "truth": truth, "top3": ranked})
    n = len(rows)
    return {"n": n, "top1_accuracy": round(hits1 / n, 4), "top3_accuracy": round(hits3 / n, 4),
            "per_class_top1": {k: f"{a}/{b}" for k, (a, b) in sorted(per.items())}, "misses": misses}


def main() -> None:
    digest = hashlib.sha256(EVAL.read_bytes()).hexdigest()
    if digest != FROZEN["sha256"]:
        raise SystemExit(f"complaints_ar.csv changed after freezing ({digest}); not evaluating.")
    rows = list(csv.DictReader(EVAL.open(encoding="utf-8-sig")))
    m3_dir = ROOT / "models/complaint_system_m3"
    m3 = EmbeddingComplaintModel(m3_dir, ROOT / "models/embeddings/bge-m3")
    result = {"frozen_sha256": digest, "bge_m3": score(m3.top, rows, FROZEN["label_map"]),
              "tfidf_english_baseline": score(ComplaintModel.load(ROOT / "models/complaint_system").top, rows,
                                              FROZEN["label_map"])}
    result["tfidf_english_baseline"].pop("misses")
    card_path = m3_dir / "card.json"
    card = json.loads(card_path.read_text(encoding="utf-8"))
    card["results_arabic"] = result
    card_path.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: (v if k == "frozen_sha256" else {x: y for x, y in v.items() if x != "misses"})
                      for k, v in result.items()}, ensure_ascii=False, indent=1))
    print("misses:", json.dumps(result["bge_m3"]["misses"][:40]))


if __name__ == "__main__":
    main()
