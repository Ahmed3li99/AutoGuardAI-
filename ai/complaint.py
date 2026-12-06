"""Complaint -> car system (model 1 of docs/AI-MECHANIC-PLAN-AR.md).

The labels come from Mechanics Stack Exchange tags chosen by the community, mapped here to 12 car systems.
A question is labelled only when its tags point to exactly one system, so the label is not a guess.
Content: CC BY-SA (each post's ContentLicense); a model trained on it keeps the attribution in its card.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

SYSTEMS: dict[str, tuple[str, str]] = {
    "brakes": ("الفرامل", "Brakes"),
    "cooling": ("التبريد والحرارة", "Cooling"),
    "electrical": ("الكهربا والبطارية والشحن", "Electrical and charging"),
    "ignition_starting": ("الإشعال والتشغيل", "Ignition and starting"),
    "engine": ("المحرك", "Engine"),
    "transmission": ("الفتيس ونقل الحركة", "Transmission and drivetrain"),
    "fuel": ("الوقود والهوا", "Fuel and air"),
    "exhaust": ("العادم والانبعاثات", "Exhaust and emissions"),
    "ac_heating": ("التكييف والدفاية", "A/C and heating"),
    "suspension": ("العفشة والتعليق", "Suspension"),
    "steering": ("الدركسيون", "Steering"),
    "tires": ("الكاوتش والجنوط", "Tires and wheels"),
}

TAG_TO_SYSTEM: dict[str, str] = {
    **dict.fromkeys(["brakes", "brake-rotor", "brake-calipers", "brake-fluid", "abs", "brake-pads", "brake-lines",
                     "parking-brake", "drum-brakes", "brake-booster", "master-cylinder"], "brakes"),
    **dict.fromkeys(["coolant", "cooling-system", "overheating", "radiator", "coolant-leak", "fan", "thermostat",
                     "water-pump", "cooling"], "cooling"),
    **dict.fromkeys(["battery", "alternator", "battery-drain", "charging", "jump-start", "battery-charger", "fuse",
                     "relay", "wiring", "electrical", "headlight", "lights", "tail-lights"], "electrical"),
    **dict.fromkeys(["starting", "starter", "ignition", "sparkplugs", "ignition-coil", "cranks-wont-run",
                     "no-crank-no-start", "cold-start", "ignition-key"], "ignition_starting"),
    **dict.fromkeys(["engine", "misfire", "rough-idle", "stall", "idle", "oil-leak", "timing-belt", "timing-chain",
                     "valve", "camshaft", "crankshaft", "cylinder-head", "head-gasket", "power-loss", "oil-consumption",
                     "piston", "knocking"], "engine"),
    **dict.fromkeys(["transmission", "automatic-transmission", "manual-transmission", "clutch", "shifting", "gears",
                     "transmission-fluid", "drivetrain", "axle", "4wd", "cv-joint", "differential"], "transmission"),
    **dict.fromkeys(["fuel-system", "fuel-injection", "fuel-injectors", "fuel-pump", "fuel-tank", "carburetor",
                     "fuel-consumption", "throttle", "air-intake", "air-filter", "maf-sensor"], "fuel"),
    **dict.fromkeys(["exhaust", "catalytic-converter", "emissions", "o2-sensor", "egr", "muffler"], "exhaust"),
    **dict.fromkeys(["ac", "hvac", "heater", "air-conditioning", "blower"], "ac_heating"),
    **dict.fromkeys(["suspension", "shock-absorber", "struts", "alignment", "bearing", "wheel-bearing",
                     "control-arm", "ball-joint", "springs"], "suspension"),
    **dict.fromkeys(["steering", "power-steering", "steering-wheel", "tie-rod", "steering-rack"], "steering"),
    **dict.fromkeys(["tires", "wheels", "sidewall-damage", "tpms", "flat-tire", "tire-pressure"], "tires"),
}

# Not cars: kept out, so the model learns car complaints only.
NOT_CAR_TAGS = frozenset({"motorcycle", "small-engine", "lawnmower", "scooter", "two-stroke", "boat", "atv",
                          "generator", "bicycle"})

_TAGS = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


def clean_text(raw: str) -> str:
    """Stack Exchange body HTML -> plain text."""
    return _SPACE.sub(" ", html.unescape(_TAGS.sub(" ", html.unescape(raw or "")))).strip()


def label_for_tags(tags: list[str]) -> str | None:
    """The one system the tags point to, or None when they point to none, to several, or to a non-car."""
    if NOT_CAR_TAGS.intersection(tags):
        return None
    systems = {TAG_TO_SYSTEM[t] for t in tags if t in TAG_TO_SYSTEM}
    return systems.pop() if len(systems) == 1 else None


def parse_tags(field: str | None) -> list[str]:
    """'|a|b|' (2024+ dumps) or '<a><b>' (older dumps) -> ['a', 'b']."""
    field = field or ""
    return [t for t in re.split(r"[|<>]+", field) if t]


def load_questions(posts_xml: str | Path):
    """Yield (id, created, title, body_text, tags, license) for every question in a Posts.xml dump."""
    import xml.etree.ElementTree as ET
    for _, el in ET.iterparse(str(posts_xml)):
        if el.tag == "row" and el.get("PostTypeId") == "1":
            yield (int(el.get("Id")), el.get("CreationDate", ""), el.get("Title", ""), clean_text(el.get("Body", "")),
                   parse_tags(el.get("Tags")), el.get("ContentLicense", ""))
        el.clear()


def load_cases(posts_xml: str | Path) -> list[dict]:
    """Every question with its accepted answer's text (or None), for the similar-cases index (model 2)."""
    import xml.etree.ElementTree as ET
    questions, answers = [], {}
    for _, el in ET.iterparse(str(posts_xml)):
        if el.tag == "row":
            kind = el.get("PostTypeId")
            if kind == "1":
                questions.append({"id": int(el.get("Id")), "created": el.get("CreationDate", ""),
                                  "title": el.get("Title", ""), "body": clean_text(el.get("Body", "")),
                                  "tags": parse_tags(el.get("Tags")), "license": el.get("ContentLicense", ""),
                                  "accepted_id": el.get("AcceptedAnswerId")})
            elif kind == "2":
                answers[el.get("Id")] = (clean_text(el.get("Body", "")), el.get("ContentLicense", ""))
        el.clear()
    for q in questions:
        answer = answers.get(q.pop("accepted_id") or "")
        q["answer"], q["answer_license"] = answer if answer else (None, None)
        q["system"] = label_for_tags(q["tags"])
        q["link"] = f"https://mechanics.stackexchange.com/q/{q['id']}"   # attribution: post, authors, license
    return questions


OLLAMA_URL = "http://127.0.0.1:11434"
CHAT_MODEL = "qwen3:8b"          # Apache 2.0; chosen by the owner for knowledge and accuracy (2026-12-02)

# Egyptian street words for car parts, so the translation keeps the part the driver named. General vocabulary,
# not taken from any test sentence.
EGYPTIAN_CAR_TERMS = {
    "كاوتش": "tire", "كاوتشات": "tires", "جنط": "wheel rim", "دركسيون": "steering wheel", "عفشة": "suspension",
    "مساعدين": "shock absorbers", "تيل": "brake pads", "طنابير": "brake drums", "اسطوانات الفرامل": "brake rotors",
    "مارش": "starter motor", "دينامو": "alternator", "رادياتير": "radiator", "ردياتير": "radiator",
    "طرمبة المية": "water pump", "طرمبة البنزين": "fuel pump", "بوجيهات": "spark plugs", "فتيس": "gearbox",
    "دبرياج": "clutch", "كلتش": "clutch", "شكمان": "exhaust", "تكييف": "air conditioning", "كمبروسر": "A/C compressor",
    "مروحة": "fan", "سير": "belt", "كاتينة": "timing chain", "كرونة": "differential", "بلي": "bearing",
    "مقص": "control arm", "بيضة": "ball joint", "عمود كردان": "drive shaft", "بواجي": "spark plugs",
}


GLOSSARY_CSV = Path(__file__).resolve().parents[1] / "data/raw/glossary/egyptian_car_terms.csv"


def car_terms(path: Path = GLOSSARY_CSV) -> dict[str, str]:
    """Built-in terms plus Gemini's street glossary (MSG-017, original authoring, not from any eval file)."""
    import csv
    terms = dict(EGYPTIAN_CAR_TERMS)
    if path.exists():
        with path.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                if row.get("term_ar") and row.get("english"):
                    terms.setdefault(row["term_ar"].strip(), row["english"].strip())
    return terms


def translation_system_prompt(terms: dict[str, str] | None = None) -> str:
    glossary = "; ".join(f"{ar} = {en}" for ar, en in (terms if terms is not None else car_terms()).items())
    return ("You translate car complaints written in Egyptian Arabic into plain English, the way a car owner "
            "would say them. Keep every symptom, sound, smell, warning light and condition (speed, cold or hot "
            "engine, braking, turning). Add nothing that is not in the complaint and do not guess a cause. "
            f"Egyptian car words: {glossary}. Output only the English translation.")


def translation_version() -> str:
    """A short fingerprint of the translation prompt, so cached translations never mix two prompts."""
    import hashlib
    return hashlib.sha256(translation_system_prompt().encode("utf-8")).hexdigest()[:10]


def ollama_chat(messages: list[dict], model: str = CHAT_MODEL, timeout: float = 180.0, think: bool = False,
                options: dict | None = None) -> str:
    """One reply from the local Ollama server. Raises OSError when it is not running, never invents a reply.

    A server error (HTTP 5xx: the model runner restarting or briefly out of GPU memory) is retried twice, a few
    seconds apart; a refused connection is not retried, so a stopped server is reported at once."""
    import json
    import time
    import urllib.error
    import urllib.request
    body = {"model": model, "messages": messages, "stream": False, "think": think,
            "options": {"temperature": 0, **(options or {})}}
    data = json.dumps(body).encode("utf-8")
    for attempt, wait in enumerate((3.0, 10.0, None)):
        req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as reply:
                return json.loads(reply.read().decode("utf-8"))["message"]["content"].strip()
        except urllib.error.HTTPError as exc:
            if exc.code < 500 or wait is None:
                raise
            time.sleep(wait)
    raise OSError("unreachable")  # pragma: no cover - the loop returns or raises


def warm_chat_model(model: str = CHAT_MODEL, keep_alive: str = "15m", timeout: float = 180.0) -> bool:
    """Load the chat model into memory before the first question: Ollama loads a model on a /api/generate request
    with no prompt, and keeps it for ``keep_alive``. Measured 6 Dec 2026 on the owner's laptop: the first question
    spent 11.6 s loading qwen3:8b. True when the server answered; False when it did not. Never raises."""
    import json
    import urllib.request
    body = json.dumps({"model": model, "keep_alive": keep_alive}).encode("utf-8")
    req = urllib.request.Request(f"{OLLAMA_URL}/api/generate", data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as reply:
            reply.read()
        return True
    except (OSError, ValueError):
        return False


def workshop_words(path: Path = GLOSSARY_CSV) -> list[tuple[str, str]]:
    """(Egyptian workshop word, its meaning in Arabic) from the street glossary, for the mechanic page's wait.
    Rows without a meaning are left out; a missing file gives an empty list."""
    import csv
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            return [(r["term_ar"].strip(), r["note"].strip()) for r in csv.DictReader(fh)
                    if (r.get("term_ar") or "").strip() and (r.get("note") or "").strip()]
    except (OSError, KeyError, csv.Error):
        return []


def translate_complaint(text: str, chat=ollama_chat) -> str:
    """Egyptian Arabic car complaint -> plain English, every symptom kept and nothing added."""
    return chat([{"role": "system", "content": translation_system_prompt()}, {"role": "user", "content": text}])


def _ids_sha256(ids: list[str]) -> str:
    import hashlib
    import json
    return hashlib.sha256(json.dumps(ids).encode("utf-8")).hexdigest()


def questions_content_sha256(questions: list[dict]) -> str:
    """REV-072: a fingerprint of the measured questions themselves: every field of every question, in id order,
    as canonical JSON (sorted keys, UTF-8, no spacing). Changing a title, body, tag or answer under the same id
    changes it; the order the questions are given in does not."""
    import hashlib
    import json
    rows = sorted(questions, key=lambda q: str(q.get("id")))
    text = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class EmbeddingComplaintModel:
    """Model 1 on multilingual sentence embeddings (an Arabic complaint lands near the English cases) plus the
    similar-cases index of model 2. Loads the local BGE-M3 copy only: no network. ``backend`` picks how BGE-M3
    runs (ai.onnx_encoder.load_encoder): "auto" uses the ONNX copy when it is present, else PyTorch."""

    def __init__(self, folder: str | Path, encoder_dir: str | Path, device: str | None = None,
                 backend: str = "auto"):
        import json

        import joblib
        import numpy as np

        from ai.onnx_encoder import load_encoder
        folder = Path(folder)
        self.encoder, self.backend = load_encoder(encoder_dir, device=device, backend=backend)
        self.classifier = joblib.load(folder / "classifier.joblib")
        self.card = json.loads((folder / "card.json").read_text(encoding="utf-8"))
        import hashlib
        self.index = np.load(folder / "case_vectors.npy").astype("float32")
        raw = (folder / "cases.jsonl").read_bytes()
        self.index_sha256 = hashlib.sha256(raw).hexdigest()          # REV-068: which index a measurement used
        self.cases = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line]
        self.held_out: dict | None = None                            # set by hold_out (REV-068)

    def _vector(self, text: str):
        return self.encoder.encode([text], normalize_embeddings=True, convert_to_numpy=True)

    def top(self, text: str, k: int = 3) -> list[tuple[str, float]]:
        proba = self.classifier.predict_proba(self._vector(text))[0]
        ranked = sorted(zip(self.classifier.classes_, proba), key=lambda x: -x[1])[:k]
        return [(str(s), float(p)) for s, p in ranked]

    def similar(self, text: str, k: int = 3) -> list[dict]:
        """The k closest real cases that have an accepted answer, with their similarity (cosine)."""
        scores = self.index @ self._vector(text)[0]
        best = scores.argsort()[::-1][:k]
        return [{**self.cases[i], "similarity": float(scores[i])} for i in best]

    def hold_out(self, questions: list[dict], near: float = 0.95) -> dict:
        """REV-068: before measuring the full path on Stack Exchange questions, take them out of the case index.

        The index holds every answered question, the 2021+ test questions included, so retrieval could hand back
        a question's own accepted answer. A case leaves the index when it has the same id as a question, the same
        title (spacing and case ignored), or a vector at ``near`` cosine or closer. Each question is a dict with
        "id" and "title" ("body" optional, as load_cases gives). Returns what was removed and the index
        fingerprint; afterwards no question shares an id or a title with the index."""
        import numpy as np

        def norm(t):
            return re.sub(r"\s+", " ", str(t or "")).strip().lower()
        ids = {str(q["id"]) for q in questions}
        titles = {norm(q.get("title")) for q in questions} - {""}
        drop = {i for i, c in enumerate(self.cases) if str(c.get("id")) in ids or norm(c.get("title")) in titles}
        by_id_or_title = len(drop)
        if questions and len(self.cases):
            texts = [f"{q.get('title', '')}. {str(q.get('body', ''))[:1000]}" for q in questions]
            vectors = self.encoder.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
            close = (np.asarray(vectors, dtype="float32") @ self.index.T >= near).any(axis=0)
            drop |= {int(i) for i in np.flatnonzero(close)}
        keep = [i for i in range(len(self.cases)) if i not in drop]
        self.index, self.cases = self.index[keep], [self.cases[i] for i in keep]
        left_ids = {str(c.get("id")) for c in self.cases} & ids
        left_titles = {norm(c.get("title")) for c in self.cases} & titles
        if left_ids or left_titles:                                  # cannot happen; a measurement must not go on
            raise RuntimeError(f"held-out questions still in the case index: {len(left_ids)} ids, "
                               f"{len(left_titles)} titles")
        self.held_out = {"index_sha256": self.index_sha256, "used_index_sha256": self.used_index_sha256(),
                         # REV-072: the fingerprint covers what each question says, not only its id: a title
                         # changed under the same id gives a different value. The ids-only one is kept apart.
                         "questions": len(questions), "questions_sha256": questions_content_sha256(questions),
                         "question_ids_sha256": _ids_sha256(sorted(ids)),
                         "removed": len(drop), "removed_by_id_or_title": by_id_or_title,
                         "removed_near_duplicates": len(drop) - by_id_or_title, "near_cosine": near,
                         "cases_left": len(self.cases)}
        return self.held_out

    def used_index_sha256(self) -> str:
        """REV-068: the index retrieval searches right now: the cases' ids in order and their vectors. Unlike
        ``index_sha256`` (the file as loaded) it changes with every hold-out."""
        import hashlib

        import numpy as np
        h = hashlib.sha256(_ids_sha256([str(c.get("id")) for c in self.cases]).encode("ascii"))
        h.update(np.ascontiguousarray(self.index, dtype="float32").tobytes())
        return h.hexdigest()


class AveragedComplaintModel:
    """The setting chosen on the development set (v1, 2026-12-02): the complaint is translated first, then the
    BGE-M3 and TF-IDF probabilities are averaged; similar cases come from the BGE-M3 index. The final v2 test
    and the app both use this class, so what was measured is what runs."""

    variant = "average_translated"

    def __init__(self, embedding: EmbeddingComplaintModel, tfidf: ComplaintModel):
        self.embedding, self.tfidf = embedding, tfidf
        self.card = embedding.card

    def top(self, text: str, k: int = 3) -> list[tuple[str, float]]:
        a, b = dict(self.embedding.top(text, 12)), dict(self.tfidf.top(text, 12))
        avg = {s: (a.get(s, 0.0) + b.get(s, 0.0)) / 2 for s in set(a) | set(b)}
        return sorted(avg.items(), key=lambda x: -x[1])[:k]

    def similar(self, text: str, k: int = 3) -> list[dict]:
        return self.embedding.similar(text, k)


class ComplaintModel:
    """A trained complaint -> system classifier with its card. ``top`` returns systems ranked by probability."""

    def __init__(self, pipeline, card: dict):
        self.pipeline, self.card = pipeline, card

    @classmethod
    def load(cls, folder: str | Path) -> ComplaintModel:
        import json

        import joblib
        folder = Path(folder)
        return cls(joblib.load(folder / "model.joblib"),
                   json.loads((folder / "card.json").read_text(encoding="utf-8")))

    def top(self, text: str, k: int = 3) -> list[tuple[str, float]]:
        proba = self.pipeline.predict_proba([text])[0]
        ranked = sorted(zip(self.pipeline.classes_, proba), key=lambda x: -x[1])[:k]
        return [(str(s), float(p)) for s, p in ranked]
