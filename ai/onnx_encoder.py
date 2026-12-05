"""BGE-M3 sentence vectors on onnxruntime, without PyTorch (the packaged EXE leaves PyTorch out).

Same revision and the same recipe as sentence-transformers uses for BGE-M3: the CLS token's hidden state,
then L2 normalisation (1_Pooling/config.json: pooling_mode_cls_token; 2_Normalize). Checked against the PyTorch
vectors by experiments/check_onnx_encoder.py (models/complaint_system_m3/onnx_check.json: 60 dev texts,
Arabic and English, cosine 1.0 and identical top-3 systems and similar cases).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

ONNX_FILES = ("model.onnx", "model.onnx_data", "tokenizer.json")   # in <encoder>/onnx/, BAAI/bge-m3 revision 5617a9f6
MAX_LENGTH = 512        # as the classifier and the case index were built (experiments/train_complaint_embed.py)


class OnnxEncoder:
    def __init__(self, onnx_dir: str | Path, max_length: int = MAX_LENGTH, threads: int | None = None):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        onnx_dir = Path(onnx_dir)
        self.tokenizer = Tokenizer.from_file(str(onnx_dir / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length)
        pad_id = self.tokenizer.token_to_id("<pad>")
        self.tokenizer.enable_padding(pad_id=1 if pad_id is None else pad_id, pad_token="<pad>")
        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
        self.session = ort.InferenceSession(str(onnx_dir / "model.onnx"), opts, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}

    def _batch(self, texts: list[str]) -> np.ndarray:
        enc = self.tokenizer.encode_batch(texts)
        feed = {"input_ids": np.array([e.ids for e in enc], dtype=np.int64),
                "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64)}
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.zeros_like(feed["input_ids"])
        outputs = self.session.run(None, {k: v for k, v in feed.items() if k in self.inputs})
        out = outputs[0]
        return out[:, 0, :] if out.ndim == 3 else out            # hidden states -> CLS; or already pooled

    def encode(self, texts, batch_size: int = 16, normalize_embeddings: bool = True, convert_to_numpy: bool = True,
               show_progress_bar: bool = False, **_ignored) -> np.ndarray:
        texts = [texts] if isinstance(texts, str) else list(texts)
        if not texts:
            return np.zeros((0, 1024), dtype=np.float32)
        vecs = np.concatenate([self._batch(texts[i:i + batch_size]) for i in range(0, len(texts), batch_size)])
        vecs = vecs.astype(np.float32)
        if normalize_embeddings:
            vecs /= np.maximum(np.linalg.norm(vecs, axis=1, keepdims=True), 1e-12)
        return vecs


def onnx_ready(encoder_dir: str | Path) -> bool:
    return all((Path(encoder_dir) / "onnx" / name).exists() for name in ONNX_FILES)


def load_encoder(encoder_dir: str | Path, device: str | None = None, backend: str = "auto"):
    """The BGE-M3 encoder and the route it runs on: "onnx" (CPU, no PyTorch: the packaged EXE) or "torch"
    (sentence-transformers). "auto" takes ONNX when its files and onnxruntime are present and no GPU was asked
    for; that also leaves the GPU to the local chat model, which failed with HTTP 500 when both shared it."""
    if backend not in ("auto", "onnx", "torch"):
        raise ValueError(f"unknown encoder backend: {backend!r}")
    encoder_dir = Path(encoder_dir)
    if backend == "onnx" or (backend == "auto" and device in (None, "cpu") and onnx_ready(encoder_dir)):
        if not onnx_ready(encoder_dir):
            raise FileNotFoundError(f"ONNX encoder files missing in {encoder_dir / 'onnx'}")
        try:
            return OnnxEncoder(encoder_dir / "onnx"), "onnx"
        except ImportError:
            if backend == "onnx":
                raise
    from sentence_transformers import SentenceTransformer  # ImportError in the EXE, which leaves PyTorch out
    encoder = SentenceTransformer(str(encoder_dir), device=device)
    encoder.max_seq_length = MAX_LENGTH
    return encoder, "torch"
