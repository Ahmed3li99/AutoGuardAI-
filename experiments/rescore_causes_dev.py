"""REV-058: rescore saved DEV cause rankings at another match threshold, without calling the chat model again.

The saved answers (models/causes/dev_<variant>.json) are kept as they are; the rescored result goes to
models/causes/dev_<variant>_t<threshold>.json with its source file, its SHA-256 and the threshold.

    .venv/Scripts/python.exe experiments/rescore_causes_dev.py single 0.68
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sentence_transformers import SentenceTransformer  # noqa: E402


def main(variant: str, threshold: float) -> None:
    src = ROOT / f"models/causes/dev_{variant}.json"
    saved = json.loads(src.read_text(encoding="utf-8"))
    enc = SentenceTransformer(str(ROOT / "models/embeddings/bge-m3"))

    def vec(texts):
        return enc.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)

    rows = []
    for d in saved["details"]:
        se = vec(d["ranked"]) @ vec(d["expected"]).T
        sw = vec(d["ranked"][:1]) @ vec(d["wrong"]).T
        best = float(se[0].max())
        rows.append({"top1_any": best >= threshold, "top1_first": float(se[0, 0]) >= threshold,
                     "top3_first": bool((se[:, 0] >= threshold).any()),
                     "wrong_first": float(sw.max()) >= threshold and float(sw.max()) > best})
    n = saved["result"]["n"]
    result = {"split": "dev", "variant": variant, "match_threshold": threshold, "n": n,
              "rescored_from": str(src.relative_to(ROOT)).replace("\\", "/"),
              "rescored_from_sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
              "original_threshold": saved["result"]["match_threshold"], "new_model_calls": 0,
              **{k: round(float(sum(r[k] for r in rows)) / n, 4)
                 for k in ("top1_any", "top1_first", "top3_first", "wrong_first")},
              "empty": round((n - len(saved["details"])) / n, 4)}   # empty rankings count as misses
    out = ROOT / f"models/causes/dev_{variant}_t{str(threshold).replace('.', '')}.json"
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))
