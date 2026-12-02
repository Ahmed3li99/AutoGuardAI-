"""Model 1 on multilingual embeddings (BGE-M3, local copy) and model 2, the similar-cases index.

Same labels and same date split as experiments/train_complaint_system.py, so the two are compared on the same
2021+ questions. Arabic accuracy is NOT measured here: that needs the frozen Arabic set (MSG-015). The Arabic
lines printed at the end are a smoke check of the path, not a result.

    .venv/Scripts/python.exe experiments/train_complaint_embed.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
from sentence_transformers import SentenceTransformer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

from ai.complaint import SYSTEMS, load_cases  # noqa: E402

POSTS = ROOT / "data/raw/mechanics_stackexchange/extracted/Posts.xml"
ENCODER = ROOT / "models/embeddings/bge-m3"
OUT = ROOT / "models/complaint_system_m3"
SPLIT_DATE = "2021-01-01"
BODY_CHARS = 1500
ANSWER_CHARS = 700
SMOKE_AR = ["الفرامل بتصفر وأنا بهدي والدواسة بقت طرية",
            "الحرارة بتعلى والمية بتغلي في الزحمة",
            "العربية مش راضية تدور والبطارية جديدة",
            "الفتيس بيخبط لما بغير من تاني لتالت",
            "التكييف بيطلع هوا سخن"]


def main() -> None:
    cases = load_cases(POSTS)
    text = {c["id"]: f"{c['title']}. {c['body'][:BODY_CHARS]}" for c in cases}
    labelled = [c for c in cases if c["system"]]
    indexed = [c for c in cases if c["answer"]]
    ids = sorted({c["id"] for c in labelled} | {c["id"] for c in indexed})

    encoder = SentenceTransformer(str(ENCODER), device="cuda")
    encoder.max_seq_length = 512
    vectors = encoder.encode([text[i] for i in ids], batch_size=32, normalize_embeddings=True,
                             convert_to_numpy=True, show_progress_bar=True).astype("float32")
    row = {qid: n for n, qid in enumerate(ids)}

    train = [c for c in labelled if c["created"] < SPLIT_DATE]
    test = [c for c in labelled if c["created"] >= SPLIT_DATE]
    clf = LogisticRegression(max_iter=3000, C=2.0, class_weight="balanced")
    clf.fit(vectors[[row[c["id"]] for c in train]], [c["system"] for c in train])
    proba = clf.predict_proba(vectors[[row[c["id"]] for c in test]])
    classes = list(clf.classes_)
    truth = np.array([classes.index(c["system"]) for c in test])
    order = np.argsort(-proba, axis=1)
    top1, top3 = float((order[:, 0] == truth).mean()), float((order[:, :3] == truth[:, None]).any(axis=1).mean())

    OUT.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, OUT / "classifier.joblib", compress=3)
    np.save(OUT / "case_vectors.npy", vectors[[row[c["id"]] for c in indexed]].astype("float16"))
    with (OUT / "cases.jsonl").open("w", encoding="utf-8") as f:
        for c in indexed:
            f.write(json.dumps({"id": c["id"], "title": c["title"], "system": c["system"], "link": c["link"],
                                "answer": c["answer"][:ANSWER_CHARS], "license": c["license"],
                                "answer_license": c["answer_license"]}, ensure_ascii=False) + "\n")
    manifest = json.loads((ENCODER / "MANIFEST.json").read_text(encoding="utf-8"))
    card = {
        "model": "complaint-system-bge-m3-v1",
        "task": "complaint text (Arabic or English) -> one of 12 car systems; plus similar solved cases. "
                "Research, outside the verdict.",
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "encoder": {"repo": manifest["repo"], "revision": manifest["revision"], "license": manifest["license"],
                    "max_seq_length": 512},
        "data": {"source": "Mechanics Stack Exchange data dump", "labelled": len(labelled),
                 "indexed_cases_with_accepted_answer": len(indexed),
                 "licenses": sorted(Counter(c["license"] for c in cases)),
                 "attribution": "each case keeps its link; authors and license are on the linked post"},
        "split": {"rule": f"created < {SPLIT_DATE} train, else test (fixed before training)",
                  "train": len(train), "test": len(test)},
        "results_test_english": {"top1_accuracy": round(top1, 4), "top3_accuracy": round(top3, 4)},
        "results_arabic": "not measured: waiting for the frozen Arabic set (channel MSG-015)",
        "limits": ["Stack Exchange cases are mostly North American cars and technical askers",
                   "a similar case is evidence of what fixed someone else's car, not a diagnosis of this one"],
        "systems": {k: v[1] for k, v in SYSTEMS.items()},
    }
    (OUT / "card.json").write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: card[k] for k in ("split", "results_test_english")}))

    smoke = encoder.encode(SMOKE_AR, normalize_embeddings=True, convert_to_numpy=True)
    index = vectors[[row[c["id"]] for c in indexed]]
    for sentence, vec, p in zip(SMOKE_AR, smoke, clf.predict_proba(smoke)):
        best = classes[int(np.argmax(p))]
        near = indexed[int(np.argmax(index @ vec))]["title"]
        print(f"SMOKE | {best} {p.max():.2f} | nearest: {near}")


if __name__ == "__main__":
    main()
