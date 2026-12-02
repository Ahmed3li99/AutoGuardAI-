"""Knowledge retrieval (plan §4, layer 7): known symptom patterns -> causes, from technical sources.

The table (data/raw/symptom_patterns/patterns.json, Gemini MSG-020) is general knowledge about car faults,
not a diagnosis of this car; every pattern keeps its source. Patterns are matched to the complaint by meaning
(BGE-M3 vectors of pattern_en), and the closest ones are added to the mechanic's evidence.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = ROOT / "data/raw/symptom_patterns/patterns.json"


APPROVALS = ROOT / "datasets/knowledge_approvals.json"


def knowledge_approved(path: Path, approvals: Path = APPROVALS) -> bool:
    """REV-057: True only when the table's entry says approved and the file on disk has that exact SHA-256."""
    import hashlib
    if not path.exists() or not approvals.exists():
        return False
    try:
        key = str(path.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except ValueError:                       # a table outside the project is listed by its full path
        key = str(path)
    entry = json.loads(approvals.read_text(encoding="utf-8")).get("tables", {}).get(key)
    return bool(entry and entry.get("status") == "approved"
                and hashlib.sha256(path.read_bytes()).hexdigest() == entry.get("sha256"))


def _cause_name(c) -> str:
    return c.get("cause", "") if isinstance(c, dict) else str(c)


KNOWN_SYSTEMS = {"brakes", "cooling", "electrical", "electrical_charging", "ignition_starting", "engine",
                 "transmission", "fuel", "exhaust", "ac_heating", "suspension", "steering", "tires"}


def pattern_problem(p) -> str | None:
    """REV-057: why a pattern record may not be used, or None when it is complete: an id, a known system, the
    pattern text, named causes, a first check and a web source."""
    if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not p["id"].strip():
        return "no id"
    if p.get("system") not in KNOWN_SYSTEMS:
        return "unknown system"
    if not isinstance(p.get("pattern_en"), str) or not p["pattern_en"].strip():
        return "no pattern text"
    causes = p.get("causes")
    if not isinstance(causes, list) or not causes or not all(_cause_name(c).strip() for c in causes):
        return "no named causes"
    if not isinstance(p.get("first_check"), str) or not p["first_check"].strip():
        return "no first check"
    if not isinstance(p.get("source_url"), str) or not p["source_url"].startswith(("https://", "http://")):
        return "no web source"
    return None


class PatternIndex:
    def __init__(self, patterns: list[dict], encode):
        """``encode(list[str]) -> np.ndarray`` of normalised vectors (the BGE-M3 encoder in the app). Incomplete
        records are left out and listed in ``rejected`` with the reason (REV-057)."""
        self.rejected = [(str(p.get("id") if isinstance(p, dict) else p), pattern_problem(p))
                         for p in patterns if pattern_problem(p)]
        self.patterns = [p for p in patterns if not pattern_problem(p)]
        self.encode = encode
        self.vectors = encode([p["pattern_en"] for p in self.patterns]) if self.patterns else np.zeros((0, 1))
        # Arabic wording too: on the dev scenarios the higher of the two scores found the right system 18/24,
        # English alone 16/24 (2026-12-02).
        self.vectors_ar = (encode([p.get("pattern_ar") or p["pattern_en"] for p in self.patterns])
                           if self.patterns else np.zeros((0, 1)))

    @classmethod
    def load(cls, encode, path: Path = PATTERNS) -> "PatternIndex | None":
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(data.get("patterns", data) if isinstance(data, dict) else data, encode)

    def closest(self, text_en: str, k: int = 3, min_similarity: float = 0.5, text_ar: str | None = None) -> list[dict]:
        if not self.patterns:
            return []
        scores = self.vectors @ self.encode([text_en])[0]
        if text_ar:
            scores = np.maximum(scores, self.vectors_ar @ self.encode([text_ar])[0])
        best = [i for i in scores.argsort()[::-1][:k] if scores[i] >= min_similarity]
        return [{**self.patterns[i], "similarity": float(scores[i])} for i in best]


WARNING_LIGHTS = ROOT / "data/raw/sportage_2021/warning_lights.json"


class WarningLightIndex:
    """Dashboard warning lights of one car's owner's manual (Kia Sportage 2021 Kuwait, Gemini MSG-017): what a
    light means and what the manual tells the owner to do, matched to the complaint by meaning."""

    def __init__(self, lights: list[dict], vehicle: str, encode):
        self.lights, self.vehicle, self.encode = lights, vehicle, encode
        self.vectors = encode([f"{x['name_ar']} {x['name_en']}" for x in lights]) if lights else np.zeros((0, 1))

    @classmethod
    def load(cls, encode, path: Path = WARNING_LIGHTS) -> "WarningLightIndex | None":
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(data.get("lights", []), data.get("vehicle", ""), encode)

    @property
    def manual_vehicle(self) -> dict | None:
        """'Kia Sportage 2021 (QLS / Kuwait D08)' -> make, model, year, market; None when it cannot be read."""
        m = re.match(r"^\s*(\S+)\s+(\S+)\s+(\d{4})\s*\(([^)]*)\)", self.vehicle or "")
        if not m:
            return None
        market = m.group(4).split("/")[-1].split()[0] if "/" in m.group(4) else ""
        return {"make": m.group(1), "model": m.group(2), "year": m.group(3), "market": market}

    def applies_to(self, vehicle: dict | None) -> bool:
        """REV-059: one car's manual speaks only for that car. Make, model, year AND market must each match
        exactly (case-insensitive whole values, no partial words). A missing field, including an unknown market,
        is no match."""
        manual = self.manual_vehicle
        if not vehicle or not manual:
            return False

        def norm(x) -> str:
            return str(x or "").strip().lower()
        return all(norm(manual[k]) and norm(manual[k]) == norm(vehicle.get(k))
                   for k in ("make", "model", "year", "market"))

    def mentioned(self, complaint: str, k: int = 2, min_similarity: float = 0.55) -> list[dict]:
        """Lights the complaint seems to talk about; only when it mentions a light or a lamp at all."""
        if not self.lights or not any(w in complaint for w in ("لمبة", "لمبه", "علامة", "علامه", "إشارة",
                                                                "اشارة", "نورت", "منورة", "منوره")):
            return []
        scores = self.vectors @ self.encode([complaint])[0]
        return [self.lights[i] for i in scores.argsort()[::-1][:k] if scores[i] >= min_similarity]


def light_lines(lights: list[dict], vehicle: str) -> list[str]:
    return [f"Warning light in the {vehicle} owner's manual p. {x.get('page', '?')} ({x.get('color', '')}): "
            f"{x['name_ar']} | meaning: {x['meaning_ar']} | the manual says: {x['manual_action_ar']}"
            for x in lights]


def pattern_lines(patterns: list[dict]) -> list[str]:
    """Evidence lines for the chat model; each says it is general knowledge and names its source."""
    lines = []
    for p in patterns:
        causes = "; ".join(f"{i}. {_cause_name(c)}" for i, c in enumerate(p["causes"], 1))
        ruled = "; ".join(_cause_name(r) for r in p.get("ruled_out") or [])
        lines.append(f"Known fault pattern (general knowledge, {p.get('source_url', 'no source')}): "
                     f"{p['pattern_en']} | causes in order: {causes}"
                     + (f" | ruled out by this pattern: {ruled}" if ruled else "")
                     + (f" | first check: {p['first_check']}" if p.get("first_check") else ""))
    return lines
