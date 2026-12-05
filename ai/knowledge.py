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
PATTERNS_V2 = ROOT / "data/raw/symptom_patterns/patterns_v2.json"   # 400 more (Gemini MSG-021), research
PATTERNS_V3 = ROOT / "data/raw/symptom_patterns/patterns_v3.json"   # v1 corrected with sources and scope (MSG-033)
# The app loads the first approved table here (newest first); approval alone switches it, no code change.
PATTERN_TABLES = (PATTERNS_V3, PATTERNS)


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
    """A cause's name, or "" when it has none: None, a number, or a dict without a text name (REV-057)."""
    if isinstance(c, str):
        return c
    if isinstance(c, dict) and isinstance(c.get("cause"), str):
        return c["cause"]
    return ""


def manual_vehicle(reference: str | None) -> dict | None:
    """'Kia Sportage 2021 (QLS / Kuwait D08) ...' -> make, model, year, market; None when it cannot be read."""
    m = re.match(r"^\s*(\S+)\s+(\S+)\s+(\d{4})\s*\(([^)]*)\)", reference or "")
    if not m:
        return None
    market = m.group(4).split("/")[-1].split()[0] if "/" in m.group(4) else ""
    return {"make": m.group(1), "model": m.group(2), "year": m.group(3), "market": market}


def same_vehicle(reference: str | None, vehicle: dict | None) -> bool:
    """REV-059/060: one car's manual speaks only for that car. Make, model, year AND market must each match
    exactly (whole values, case-insensitive). A missing field, including an unknown market, is no match."""
    manual = manual_vehicle(reference)
    if not vehicle or not manual:
        return False

    def norm(x) -> str:
        return str(x or "").strip().lower()
    return all(norm(manual[k]) and norm(manual[k]) == norm(vehicle.get(k)) for k in ("make", "model", "year", "market"))


KNOWN_SYSTEMS = {"brakes", "cooling", "electrical", "electrical_charging", "ignition_starting", "engine",
                 "transmission", "fuel", "exhaust", "ac_heating", "suspension", "steering", "tires"}

# REV-064: what a pattern's scope demands of the car, keyed by the scope's wording (lower case, notes in
# brackets removed). {} means any passenger car. A requirement the car's known facts cannot meet, including
# an unknown fact, keeps the pattern out of the evidence; wording not listed here is treated the same way.
AUTOMATIC = frozenset({"automatic", "dct", "cvt", "45rfe", "545rfe"})
VEHICLE_SCOPES: dict[str, dict] = {
    "general passenger vehicles": {},
    "automatic transmission vehicles": {"transmission": AUTOMATIC},
    "manual transmission vehicles only": {"transmission": frozenset({"manual"})},
    "kia sportage 2021 qls": {"make": {"kia"}, "model": {"sportage"}, "year": {2021}, "market": {"kuwait"}},
    "kia vehicles covered by aa1car idler pulley bulletin": {"make": {"kia"}},
    "chrysler / dodge / jeep 45rfe & 545rfe electronic automatic transmissions only":
        {"make": {"chrysler", "dodge", "jeep"}, "transmission": frozenset({"45rfe", "545rfe"})},
    "2021-2022 hyundai & kia dual-clutch transmission recall scope":
        {"make": {"hyundai", "kia"}, "year": {2021, 2022}, "transmission": frozenset({"dct"})},
    "fwd / awd independent-axle vehicles equipped with cv halfshafts": {"drivetrain": {"fwd", "awd"}},
    "rwd / awd vehicles with longitudinal driveshaft & u-joints only": {"drivetrain": {"rwd", "awd"}},
    "all-wheel-drive vehicles only": {"drivetrain": {"awd"}},
    "vehicles equipped with rear drum brakes only": {"equipment": "rear_drum_brakes"},
    "gasoline direct injection vehicles only": {"equipment": "gdi"},
    "turbocharged vehicles only": {"equipment": "turbo"},
    "older rwd / truck / suv models with engine-driven thermostatic clutch fan only": {"equipment": "clutch_fan"},
    "diesel vehicles": {"equipment": "diesel"},
    "modern vehicles using r-1234yf refrigerant only": {"equipment": "r1234yf"},
    "vehicles equipped with run-flat tires and tpms only": {"equipment": "run_flat_tpms"},
}
EQUIPMENT_SCOPES: dict[str, dict] = {
    "obd-ii / ecm fault-monitored vehicles": {},
    "hydraulic disc/power-assisted braking system": {},
    "legacy carburetor / early efi": {"equipment": "carburetor_or_early_efi"},
    "abs / esc wheel-speed sensor & hydraulic modulator systems": {"equipment": "abs"},
    "electric power steering only": {"equipment": "eps"},
    "hydraulic power steering pump & rack only": {"equipment": "hps"},
    "smart key / push-button start & immobilizer system only": {"equipment": "smart_key"},
    "mechanical/hydraulic rear drum brakes only": {"equipment": "rear_drum_brakes"},
    "electronic parking brake rear caliper actuator system only": {"equipment": "epb"},
    "hid / led aftermarket or oem headlight assemblies": {"equipment": "hid_led_headlights"},
    "direct/indirect tpms equipped vehicles": {"equipment": "tpms"},
}
_TRANSMISSION_WORDS = {
    "automatic": "automatic", "auto": "automatic", "at": "automatic", "a/t": "automatic",
    "أوتوماتيك": "automatic", "اوتوماتيك": "automatic", "اتوماتيك": "automatic",
    "manual": "manual", "mt": "manual", "m/t": "manual", "مانيوال": "manual", "عادي": "manual",
    "dct": "dct", "dual-clutch": "dct", "dual clutch": "dct", "cvt": "cvt",
}


# A bulletin or recall covers chosen models and build ranges, not every car of the make or year (Codex,
# MSG-035): matching the make, year or gearbox does not prove coverage, so such a pattern needs the car's own
# confirmation (``bulletins``: the pattern ids a VIN or dealer check confirmed for this car).
_BULLETIN = re.compile(r"\b(?:bulletins?|recalls?|campaigns?|tsbs?)\b")


def _scope_key(text) -> str:
    """'Gasoline Direct Injection (GDI) vehicles ONLY' -> 'gasoline direct injection vehicles only'."""
    return re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", str(text or ""))).strip().lower()


def _scope_rule(text, table: dict[str, dict], general_prefixes: tuple[str, ...] = ()) -> dict | None:
    key = _scope_key(text)
    if not key or key.startswith(general_prefixes):
        return {}
    return table.get(key)


def _transmission(value) -> str:
    word = str(value or "").strip().lower()
    return _TRANSMISSION_WORDS.get(word, word)


def pattern_applies(p: dict, vehicle: dict | None) -> str | None:
    """REV-064: why this pattern may not be shown for this car, or None when it may.

    A table without scope fields (v1, v2) speaks of passenger cars in general. With scope fields, every
    requirement of the vehicle scope and the equipment scope must be met by a known fact about the car:
    make, model, year and market (from «عربياتي» or the session), and, when given, ``transmission``,
    ``drivetrain`` and ``equipment`` (a list of words such as "turbo" or "abs"). A pattern tied to a bulletin
    or a recall also needs its id in the car's ``bulletins``: matching the specification is not coverage."""
    if "vehicle_scope" not in p and "equipment_scope" not in p:
        return None
    vehicle_rule = _scope_rule(p.get("vehicle_scope"), VEHICLE_SCOPES)
    equipment_rule = _scope_rule(p.get("equipment_scope"), EQUIPMENT_SCOPES, ("standard ",))
    if vehicle_rule is None or equipment_rule is None:
        return "scope wording not recognised"
    car = vehicle or {}
    for rule in (vehicle_rule, equipment_rule):
        for field, allowed in rule.items():
            if field == "equipment":
                have = {str(x).strip().lower() for x in car.get("equipment") or []}
                if allowed not in have:
                    return f"equipment {allowed} not known on this car"
                continue
            raw = car.get(field)
            if raw is None or str(raw).strip() == "":
                return f"{field} unknown"
            if field == "year":
                try:
                    value = int(str(raw).strip())
                except ValueError:
                    return "year unknown"
            elif field == "transmission":
                value = _transmission(raw)
            else:
                value = str(raw).strip().lower()
            if value not in allowed:
                return f"{field} differs"
    if _BULLETIN.search(_scope_key(p.get("vehicle_scope"))):
        confirmed = {str(x).strip().lower() for x in car.get("bulletins") or []}
        if str(p.get("id", "")).strip().lower() not in confirmed:
            return "bulletin or recall coverage not proven"
    return None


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


def approved_pattern_table(approvals: Path | None = None) -> Path | None:
    """The pattern table the app may load: the first of PATTERN_TABLES that is approved with its exact fingerprint."""
    return next((p for p in PATTERN_TABLES if knowledge_approved(p, *([approvals] if approvals else []))), None)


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
    def load(cls, encode, path: Path = PATTERNS) -> PatternIndex | None:
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(data.get("patterns", data) if isinstance(data, dict) else data, encode)

    @classmethod
    def load_many(cls, encode, paths) -> PatternIndex | None:
        """The records of every given table that exists, as one index; None when none exists."""
        records = []
        for path in paths:
            if Path(path).exists():
                data = json.loads(Path(path).read_text(encoding="utf-8"))
                records += data.get("patterns", data) if isinstance(data, dict) else data
        return cls(records, encode) if records else None

    def closest(self, text_en: str, k: int = 3, min_similarity: float = 0.5, text_ar: str | None = None,
                vehicle: dict | None = None, withheld: list | None = None) -> list[dict]:
        """The k closest patterns that may be shown for this car (REV-064). A close pattern whose scope this
        car is not known to match is skipped and, when ``withheld`` is a list, added to it as (id, reason)."""
        if not self.patterns:
            return []
        scores = self.vectors @ self.encode([text_en])[0]
        if text_ar:
            scores = np.maximum(scores, self.vectors_ar @ self.encode([text_ar])[0])
        best = []
        for i in scores.argsort()[::-1]:
            if len(best) == k or scores[i] < min_similarity:
                break
            reason = pattern_applies(self.patterns[i], vehicle)
            if reason is None:
                best.append(i)
            elif withheld is not None:
                withheld.append((self.patterns[i]["id"], reason))
        return [{**self.patterns[i], "similarity": float(scores[i])} for i in best]


WARNING_LIGHTS = ROOT / "data/raw/sportage_2021/warning_lights.json"


class WarningLightIndex:
    """Dashboard warning lights of one car's owner's manual (Kia Sportage 2021 Kuwait, Gemini MSG-017): what a
    light means and what the manual tells the owner to do, matched to the complaint by meaning."""

    def __init__(self, lights: list[dict], vehicle: str, encode):
        self.lights, self.vehicle, self.encode = lights, vehicle, encode
        self.vectors = encode([f"{x['name_ar']} {x['name_en']}" for x in lights]) if lights else np.zeros((0, 1))

    @classmethod
    def load(cls, encode, path: Path = WARNING_LIGHTS) -> WarningLightIndex | None:
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(data.get("lights", []), data.get("vehicle", ""), encode)

    @property
    def manual_vehicle(self) -> dict | None:
        return manual_vehicle(self.vehicle)

    def applies_to(self, vehicle: dict | None) -> bool:
        return same_vehicle(self.vehicle, vehicle)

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
    """Evidence lines for the chat model; each says it is general knowledge, names its source and, when the
    table gives one, the vehicles and equipment it applies to (REV-064)."""
    lines = []
    for p in patterns:
        causes = "; ".join(f"{i}. {_cause_name(c)}" for i, c in enumerate(p["causes"], 1))
        ruled = "; ".join(_cause_name(r) for r in p.get("ruled_out") or [])
        scope = "; ".join(f"{label}: {p[field]}" for field, label in (("vehicle_scope", "applies to"),
                                                                       ("equipment_scope", "equipment"))
                          if str(p.get(field) or "").strip())
        lines.append(f"Known fault pattern (general knowledge, {p.get('source_url', 'no source')}): "
                     f"{p['pattern_en']}"
                     + (f" | {scope}" if scope else "")
                     + f" | causes in order: {causes}"
                     + (f" | ruled out by this pattern: {ruled}" if ruled else "")
                     + (f" | first check: {p['first_check']}" if p.get("first_check") else ""))
    return lines
