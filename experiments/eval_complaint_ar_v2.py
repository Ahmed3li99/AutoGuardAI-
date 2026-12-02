"""FINAL Arabic test of "translate with the local chat model, then classify" on the frozen v2 complaints.

One run only: it refuses when data/eval/FROZEN.json already lists an evaluation for v2, or when the file's
SHA-256 changed. The pipeline and its settings must be fixed on v1 (development) before this runs; the
chosen variant is passed by name and recorded with the result.

    .venv/Scripts/python.exe experiments/eval_complaint_ar_v2.py bge_m3_translated
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.complaint import (AveragedComplaintModel, ComplaintModel, EmbeddingComplaintModel,  # noqa: E402
                          translate_complaint, translation_version)

FROZEN_PATH = ROOT / "data/eval/FROZEN.json"
V2 = ROOT / "data/eval/complaints_ar_v2.csv"


def main(variant: str) -> None:
    frozen = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))
    entry = frozen["complaints_ar_v2.csv"]
    if entry["evaluations"]:
        raise SystemExit("v2 was already used as the final test; a new frozen set is needed for another run.")
    digest = hashlib.sha256(V2.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise SystemExit(f"complaints_ar_v2.csv changed after freezing ({digest}); not evaluating.")
    rows = list(csv.DictReader(V2.open(encoding="utf-8-sig")))
    tfidf = ComplaintModel.load(ROOT / "models/complaint_system")
    m3 = EmbeddingComplaintModel(ROOT / "models/complaint_system_m3", ROOT / "models/embeddings/bge-m3")

    def rank(text_en: str) -> list[str]:
        if variant == "bge_m3_translated":
            probs = dict(m3.top(text_en, 12))
        elif variant == "tfidf_translated":
            probs = dict(tfidf.top(text_en, 12))
        elif variant == "average_translated":
            probs = dict(AveragedComplaintModel(m3, tfidf).top(text_en, 12))   # the class the app uses
        else:
            raise SystemExit(f"unknown variant {variant}")
        return [s for s, _ in sorted(probs.items(), key=lambda x: -x[1])]

    hits1 = hits3 = 0
    per: dict[str, list[int]] = {}
    for r in rows:
        truth = entry["label_map"].get(r["system"], r["system"])
        ranked = rank(translate_complaint(r["text"]))
        hits1 += ranked[0] == truth
        hits3 += truth in ranked[:3]
        per.setdefault(truth, [0, 0])
        per[truth][0] += ranked[0] == truth
        per[truth][1] += 1
    n = len(rows)
    result = {"date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "variant": variant,
              "translation_prompt": translation_version(), "chat_model": "qwen3:8b (Ollama)",
              "n": n, "top1": round(hits1 / n, 4), "top3": round(hits3 / n, 4),
              "per_class_top1": {k: f"{a}/{b}" for k, (a, b) in sorted(per.items())}}
    entry["evaluations"].append(result)
    entry["status"] = "used once as the final test; a new frozen set is needed for any changed model"
    FROZEN_PATH.write_text(json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8")
    card_path = ROOT / "models/complaint_system_m3/card.json"
    card = json.loads(card_path.read_text(encoding="utf-8"))
    card["results_arabic_v2_final"] = {**result, "frozen_sha256": digest}
    card_path.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "bge_m3_translated")
