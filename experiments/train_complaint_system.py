"""Train model 1 (complaint -> car system) on Mechanics Stack Exchange, baseline version (TF-IDF + logistic
regression). English only: the Arabic path needs the multilingual step of docs/AI-MECHANIC-PLAN-AR.md.

Split by date, fixed before training: questions created before 2021-01-01 train, the rest test. Nothing from
the test years is used to pick features or settings.

    .venv/Scripts/python.exe experiments/train_complaint_system.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402

from ai.complaint import SYSTEMS, label_for_tags, load_questions  # noqa: E402

POSTS = ROOT / "data/raw/mechanics_stackexchange/extracted/Posts.xml"
OUT = ROOT / "models/complaint_system"
SPLIT_DATE = "2021-01-01"
BODY_CHARS = 1500            # the complaint is at the start; long bodies drift into repair talk


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    rows = []
    for qid, created, title, body, tags, lic in load_questions(POSTS):
        system = label_for_tags(tags)
        if system:
            rows.append((qid, created, f"{title}. {body[:BODY_CHARS]}", system, lic))
    train = [r for r in rows if r[1] < SPLIT_DATE]
    test = [r for r in rows if r[1] >= SPLIT_DATE]
    pipe = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=200_000, sublinear_tf=True, stop_words="english"),
        LogisticRegression(max_iter=2000, C=4.0, class_weight="balanced"))
    pipe.fit([r[2] for r in train], [r[3] for r in train])

    proba = pipe.predict_proba([r[2] for r in test])
    classes = list(pipe.classes_)
    truth = np.array([classes.index(r[3]) for r in test])
    order = np.argsort(-proba, axis=1)
    top1 = float((order[:, 0] == truth).mean())
    top3 = float((order[:, :3] == truth[:, None]).any(axis=1).mean())
    per_class = {c: {"n": int((truth == i).sum()),
                     "recall_top1": float((order[truth == i, 0] == i).mean()) if (truth == i).any() else None}
                 for i, c in enumerate(classes)}
    majority = Counter(r[3] for r in train).most_common(1)[0][0]
    card = {
        "model": "complaint-system-tfidf-v1",
        "task": "complaint text -> one of 12 car systems (English); research, outside the verdict",
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data": {"source": "Mechanics Stack Exchange data dump", "posts_xml_sha256": sha256(POSTS),
                 "license": sorted(Counter(r[4] for r in rows)), "labelled_questions": len(rows),
                 "label_rule": "community tags mapped by ai.complaint.TAG_TO_SYSTEM; exactly one system; non-car tags out"},
        "split": {"rule": f"created < {SPLIT_DATE} train, else test (fixed before training)",
                  "train": len(train), "test": len(test)},
        "settings": {"tfidf": "1-2 grams, min_df 2, sublinear", "classifier": "logistic regression C=4 balanced",
                     "body_chars": BODY_CHARS},
        "results_test": {"top1_accuracy": round(top1, 4), "top3_accuracy": round(top3, 4),
                         "majority_baseline_top1": round(float((truth == classes.index(majority)).mean()), 4),
                         "per_class": per_class},
        "limits": ["English questions only; Arabic complaints need the multilingual model",
                   "Stack Exchange askers describe problems more technically than most drivers",
                   "Not evaluated against the acceptance protocol; not approved for the verdict"],
        "systems": {k: v[1] for k, v in SYSTEMS.items()},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, OUT / "model.joblib", compress=3)
    (OUT / "card.json").write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: card[k] for k in ("split", "results_test")}, indent=1)[:2500])


if __name__ == "__main__":
    main()
