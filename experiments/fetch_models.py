"""Download the local models the mechanic assistant uses (docs/AI-MECHANIC-PLAN-AR.md), once, into models/.

Only the files the program loads are fetched, and each file's size and SHA-256 are written next to it, so the
same model can be checked later and on the packaged app.

    .venv/Scripts/python.exe experiments/fetch_models.py
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from huggingface_hub import HfApi, snapshot_download

ROOT = Path(__file__).resolve().parents[1]

MODELS = {
    # BAAI/bge-m3, MIT: multilingual sentence embeddings (Arabic included). Dense weights and tokenizer only:
    # the ONNX copy and the ColBERT/sparse heads are not used.
    "bge-m3": {"repo": "BAAI/bge-m3", "dest": ROOT / "models/embeddings/bge-m3", "license": "mit",
               "allow": ["config.json", "pytorch_model.bin", "tokenizer.json", "tokenizer_config.json",
                         "special_tokens_map.json", "sentencepiece.bpe.model", "modules.json",
                         "sentence_bert_config.json", "config_sentence_transformers.json", "1_Pooling/*"]},
    # The same BGE-M3 revision exported to ONNX: runs on onnxruntime without PyTorch, so the packaged EXE (which
    # leaves PyTorch out) can still run the mechanic's encoder.
    "bge-m3-onnx": {"repo": "BAAI/bge-m3", "dest": ROOT / "models/embeddings/bge-m3", "license": "mit",
                    "allow": ["onnx/*"]},
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    api = HfApi()
    for name, spec in MODELS.items():
        info = api.model_info(spec["repo"])
        snapshot_download(spec["repo"], revision=info.sha, local_dir=spec["dest"], allow_patterns=spec["allow"])
        files = {str(p.relative_to(spec["dest"])).replace("\\", "/"): {"bytes": p.stat().st_size, "sha256": sha256(p)}
                 for p in sorted(spec["dest"].rglob("*")) if p.is_file() and ".cache" not in p.parts}
        manifest = {"repo": spec["repo"], "revision": info.sha, "license": spec["license"], "files": files}
        (spec["dest"] / "MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(name, info.sha, sum(f["bytes"] for f in files.values()) // 1_000_000, "MB")


if __name__ == "__main__":
    main()
