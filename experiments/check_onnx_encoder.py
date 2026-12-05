"""Check that the ONNX BGE-M3 encoder gives the same results as the PyTorch one before the app relies on it.

Compares, on development text only (v1 Arabic complaints, now dev, and their cached English translations):
the cosine between corresponding vectors, and whether model 1's top 3 systems and its top 3 similar cases match.
Nothing is tuned here; the check either passes or the app keeps the PyTorch encoder.

    .venv/Scripts/python.exe experiments/check_onnx_encoder.py
Output: models/complaint_system_m3/onnx_check.json (tracked; models/embeddings/ is not)
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib
import numpy as np
from sentence_transformers import SentenceTransformer

from ai.onnx_encoder import OnnxEncoder

ENC = ROOT / "models/embeddings/bge-m3"
M3 = ROOT / "models/complaint_system_m3"


def main() -> None:
    with (ROOT / "data/eval/complaints_ar.csv").open(encoding="utf-8-sig") as f:
        arabic = [r["text"] for r in csv.DictReader(f)][:30]
    cache = sorted((M3 / "dev").glob("translations_v1_*.jsonl"))
    english = [json.loads(line)["en"] for line in cache[-1].read_text(encoding="utf-8").splitlines()[:30]] \
        if cache else []
    texts = arabic + english

    torch_enc = SentenceTransformer(str(ENC), device="cpu")
    t0 = time.perf_counter()
    a = torch_enc.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
    t_torch = time.perf_counter() - t0
    onnx_enc = OnnxEncoder(ENC / "onnx")
    t0 = time.perf_counter()
    b = onnx_enc.encode(texts)
    t_onnx = time.perf_counter() - t0
    cos = (a * b).sum(axis=1)

    clf = joblib.load(M3 / "classifier.joblib")
    index = np.load(M3 / "case_vectors.npy").astype("float32")
    same_systems = [list(np.argsort(-p)[:3]) == list(np.argsort(-q)[:3])
                    for p, q in zip(clf.predict_proba(a), clf.predict_proba(b))]
    same_cases = [list(np.argsort(-(index @ x))[:3]) == list(np.argsort(-(index @ y))[:3]) for x, y in zip(a, b)]
    result = {"revision": json.loads((ENC / "MANIFEST.json").read_text(encoding="utf-8"))["revision"],
              "n_texts": len(texts), "n_arabic": len(arabic), "n_english": len(english),
              "cosine_min": round(float(cos.min()), 6), "cosine_mean": round(float(cos.mean()), 6),
              "same_top3_systems": f"{sum(same_systems)}/{len(texts)}",
              "same_top3_cases": f"{sum(same_cases)}/{len(texts)}",
              "seconds_cpu": {"pytorch": round(t_torch, 1), "onnx": round(t_onnx, 1)},
              "rule": "passes when every cosine >= 0.999 and every top-3 system list is identical",
              "passes": bool(cos.min() >= 0.999 and all(same_systems))}
    (M3 / "onnx_check.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
