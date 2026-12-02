"""DEVELOPMENT check of "translate, then classify" on data/eval/complaints_ar.csv (v1).

v1 was used once as a final test (data/eval/FROZEN.json) and is a development set from then on: the numbers
here choose between variants and are NOT a final result. The final Arabic result comes from v2 (MSG-016).

Translations are cached in models/complaint_system_m3/dev/translations_v1.jsonl so a rerun does not ask the
chat model again.

    .venv/Scripts/python.exe experiments/dev_complaint_translate.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from ai.complaint import (ComplaintModel, EmbeddingComplaintModel, translate_complaint,  # noqa: E402
                          translation_version)

DEV = ROOT / "data/eval/complaints_ar.csv"
LABELS = {"electrical_charging": "electrical"}
# One cache per translation prompt: changing the glossary or the wording never reuses older translations.
CACHE = ROOT / f"models/complaint_system_m3/dev/translations_v1_{translation_version()}.jsonl"


def translations(rows) -> dict[str, str]:
    done = {}
    if CACHE.exists():
        done = {d["id"]: d["en"] for d in map(json.loads, CACHE.read_text(encoding="utf-8").splitlines()) if d}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with CACHE.open("a", encoding="utf-8") as f:
        for r in rows:
            if r["id"] not in done:
                done[r["id"]] = translate_complaint(r["text"])
                f.write(json.dumps({"id": r["id"], "en": done[r["id"]]}, ensure_ascii=False) + "\n")
                f.flush()
    return done


def ranked_from(proba_by_system: dict[str, float]) -> list[str]:
    return [s for s, _ in sorted(proba_by_system.items(), key=lambda x: -x[1])]


def main() -> None:
    rows = list(csv.DictReader(DEV.open(encoding="utf-8-sig")))
    en = translations(rows)
    tfidf = ComplaintModel.load(ROOT / "models/complaint_system")
    m3 = EmbeddingComplaintModel(ROOT / "models/complaint_system_m3", ROOT / "models/embeddings/bge-m3")

    def probs(model, text):
        return dict(model.top(text, 12))

    variants = {
        "bge_m3_original": lambda r: ranked_from(probs(m3, r["text"])),
        "tfidf_translated": lambda r: ranked_from(probs(tfidf, en[r["id"]])),
        "bge_m3_translated": lambda r: ranked_from(probs(m3, en[r["id"]])),
        "average_translated": lambda r: ranked_from({s: (probs(tfidf, en[r["id"]]).get(s, 0) +
                                                          probs(m3, en[r["id"]]).get(s, 0)) / 2
                                                     for s in probs(m3, en[r["id"]])}),
    }
    report = {"set": "complaints_ar.csv v1 (DEVELOPMENT, not final)", "n": len(rows),
              "translation_prompt": translation_version(), "variants": {}}
    for name, rank in variants.items():
        ranks = [rank(r) for r in rows]
        truth = [LABELS.get(r["system"], r["system"]) for r in rows]
        top1 = float(np.mean([rk[0] == t for rk, t in zip(ranks, truth)]))
        top3 = float(np.mean([t in rk[:3] for rk, t in zip(ranks, truth)]))
        report["variants"][name] = {"top1": round(top1, 4), "top3": round(top3, 4)}
    out = ROOT / f"models/complaint_system_m3/dev/dev_report_v1_{translation_version()}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
