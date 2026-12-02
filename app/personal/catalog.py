"""Offline inventory and capability preview for the personal vehicle project."""
import csv
import hashlib
import json
from io import TextIOWrapper
from pathlib import Path

QUESTIONS = {"fog_switch": "التحكم في نور الشبورة", "welcome_light": "إضاءة الترحيب"}
IDENTITY = ("make", "model", "year", "market", "equipment", "module", "software", "tool")
DEMO = dict(zip(IDENTITY, ("Demo", "Bench", 2021, "LAB", "Lighting A", "Demo BCM", "1.0", "Simulator")))
# The demo reference is available only from the explicit simulation command.
DEMO_REFERENCE = {"vehicle": DEMO, "feature": "welcome_light", "options": ["off", "on"],
                  "source": "demo-lighting-v1"}
REFERENCES = ()  # Real records enter here after checking the applicable manufacturer reference.


_MISSING_TEXT = {"", "nan", "none", "null", "na"}


def _clean_text(value: object) -> str:
    return str(value).strip() if value is not None else ""


def discover(vehicle, references=REFERENCES):
    if not isinstance(vehicle, dict):
        raise ValueError("ملف هوية السيارة يجب أن يكون كائن JSON.")
    for key in IDENTITY:
        value = vehicle.get(key)
        if value is None:
            continue
        if key == "year":
            if type(value) is not int or not 1886 <= value <= 2100:
                raise ValueError("سنة الموديل غير صالحة.")
        elif not isinstance(value, str):
            raise ValueError(f"قيمة غير صالحة للحقل {key}")
    missing = [k for k in IDENTITY if not vehicle.get(k) or not str(vehicle[k]).strip()]
    matches = [] if missing else [
        {"id": ref["feature"], "source": ref["source"], "options": ref["options"]}
        for ref in references if all(
            (vehicle[k] == ref["vehicle"][k] if k == "year" else _clean_text(vehicle[k]) == _clean_text(ref["vehicle"][k]))
            for k in IDENTITY
        )
    ]
    manual = json.loads(Path(__file__).with_name("owner_options.json").read_text(encoding="utf-8"))
    owner_options = [entry for entry in manual if all(
        str(vehicle.get(k, "")).strip().casefold() == str(entry[k]).casefold()
        for k in ("make", "model", "year", "market")
    )]
    return {"vehicle_as_entered": {k: vehicle.get(k) for k in IDENTITY}, "missing_identity": missing,
            "manual_options_to_check": owner_options,
            "status": "documented" if matches else "unconfirmed", "documented_options": matches}


def inspect(vehicle, feature, references=REFERENCES):
    inventory = discover(vehicle, references)
    report = {"feature": QUESTIONS.get(feature, feature), "vehicle_as_entered": inventory["vehicle_as_entered"],
              "status": "unconfirmed", "missing_identity": inventory["missing_identity"],
              "reason": "يلزم دليل قدرة يطابق العربية وتجهيزها ووحدتها وإصدارها والأداة."}
    for option in inventory["documented_options"]:
        if option["id"] == feature:
            return {**report, "status": "documented", "reason": "تطابقت حقول الهوية مع سجل القدرة.",
                    "source": option["source"], "options": option["options"]}
    report["manual_options_to_check"] = [entry for entry in inventory["manual_options_to_check"]
                                         if entry["id"] == feature]
    return report


def read_recording(csv_path):
    meta = json.loads(csv_path.with_suffix(".json").read_text(encoding="utf-8-sig"))
    if not isinstance(meta, dict) or meta.get("recorded_by") != "tools/obd_mcp":
        raise ValueError("بيانات التسجيل المرافقة لا تحمل معرف موصل المشروع.")
    record = meta.get("recording")
    with csv_path.open("rb") as stream:
        if not isinstance(record, dict) or hashlib.file_digest(stream, "sha256").hexdigest() != record.get("csv_sha256"):
            raise ValueError("بصمة التسجيل لا تطابق الملف المرافق.")
        stream.seek(0)
        reader = csv.DictReader(TextIOWrapper(stream, encoding="utf-8-sig", newline=""))
        if "t_s" not in (reader.fieldnames or []):
            raise ValueError("عمود زمن التسجيل مفقود.")
        signals = {"rpm", "speed_kmh", "coolant_temp_c", "fuel_level_pct", "control_module_voltage", "scan_tool_voltage"}
        found = set()
        samples = 0
        for row in reader:
            samples += 1
            found.update(k for k in signals if _clean_text(row.get(k, "")).casefold() not in _MISSING_TEXT)
    return {"origin_as_recorded": meta.get("origin"), "rows": samples,
            "nonempty_signal_columns": sorted(found), "csv_sha256": record["csv_sha256"]}


def simulate(value):
    state = {"welcome_light": "off"}
    preview = inspect(DEMO, "welcome_light", [DEMO_REFERENCE])
    original = state["welcome_light"]
    if preview["status"] != "documented" or value not in preview["options"]:
        raise ValueError("قيمة خارج سجل قدرة المحاكي.")
    state["welcome_light"] = value
    readback = state["welcome_light"]
    state["welcome_light"] = original
    return {"mode": "simulation", "preview": preview, "original": original, "requested": value,
            "readback": readback, "restored_readback": state["welcome_light"], "physical_behavior": "untested"}
