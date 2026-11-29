"""The bundled trip library, defined once for every screen that offers it (T17: Home and advanced import)."""
from __future__ import annotations

import json

from app.i18n import pick
from core.paths import SAMPLE_DIR

SAMPLE_LABELS = {
    "toyota_carobd_long10.csv": ("رحلة طويلة على الطريق (41 دقيقة)", "Long highway trip (41 min)"),
    "toyota_carobd_ufpe7.csv": ("رحلة داخل الجامعة، سرعة قليلة (19 دقيقة)", "Campus trip, low speed (19 min)"),
    "toyota_carobd_idle3.csv": ("العربية واقفة والمحرك شغال (11 دقيقة)", "Parked, engine idling (11 min)"),
    "dieselobd_test_excerpt_3000rows.xlsx": ("عربيات ديزل — ملف Excel بدون وقت",
                                             "Diesel cars — Excel file without time"),
}


def sample_choices() -> list[tuple[str, str]]:
    """(label in the interface language, file path) for each bundled trip: the known trips first in a fixed
    order, then any other file with the label from SAMPLES.json, or its file name."""
    manifest = SAMPLE_DIR / "SAMPLES.json"
    fallback = {}
    if manifest.exists():
        fallback = {d["file"]: d["label"] for d in json.loads(manifest.read_text(encoding="utf-8"))["samples"]}
    order = list(SAMPLE_LABELS)
    files = [p for p in SAMPLE_DIR.glob("*") if p.suffix.lower() in (".csv", ".xlsx", ".json")
             and p.name != "SAMPLES.json"]
    files.sort(key=lambda p: (order.index(p.name) if p.name in order else len(order), p.name))
    out = []
    for p in files:
        ar, en = SAMPLE_LABELS.get(p.name, (fallback.get(p.name, p.name),) * 2)
        out.append((pick(ar, en), str(p)))
    return out
