"""REV-054: version 2 of the diagnosis scenarios, built from the owner's two reviews (5 Dec 2026).

First review (data/eval/diagnosis_v1_owner_review.json): of the 45 scenarios left after the first 15 were isolated,
the owner confirmed 18, isolated 5, and marked 22 as needing a fix, with a note for each. CORRECTIONS turns each
note into the corrected reference: expected causes in order (English, as the evaluation compares them), the same
in Arabic for the owner, ruled-out causes his note says must not be ruled out, and the urgency where his note
changes it. Second review (data/eval/diagnosis_v2_owner_confirm.json): he accepted 13 and asked for 9 edits, which
are applied here, including splitting 060 into two complaints (SPLITS) and letting 050's causes count in any order.

    .venv/Scripts/python.exe experiments/diagnosis_v2_corrections.py     # writes v2 and its split
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "data/eval/diagnosis_scenarios_v1.json"
V1_SPLIT = ROOT / "data/eval/diagnosis_split_v1.json"
REVIEW = ROOT / "data/eval/diagnosis_v1_owner_review.json"
V2 = ROOT / "data/eval/diagnosis_scenarios_v2.json"
V2_SPLIT = ROOT / "data/eval/diagnosis_split_v2.json"

# id: (expected EN, expected AR, ruled-out causes to drop, new urgency or None, what changed in Arabic)
CORRECTIONS: dict[str, tuple[list[str], list[str], list[str], str | None, str]] = {
    "diag_scen_001": (
        ["brake rotor thickness variation from uneven pad deposits or rust", "warped front brake rotor (lateral runout)",
         "uneven or rusty wheel hub mounting surface"],
        ["الطنبورة تخانتها مش متساوية من ترسيب التيل أو الصدا", "طنبورة أمامي معووجة", "وش الصرة مش مستوي أو مصدّي"],
        [], None, "قدّمت اختلاف التخانة على الاعوجاج، والصرة تالت."),
    "diag_scen_003": (
        ["air trapped in brake lines", "brake master cylinder internal bypass or external brake fluid leak",
         "rear drum brakes out of adjustment"],
        ["هوا في مواسير الفرامل", "الماستر بيفوّت من جوه أو تهريب زيت فرامل من برا", "فرامل الدرام الخلفي محتاجة ضبط (لو درام)"],
        [], None, "الهوا بقى الأول، والماستر أو التهريب تاني، وضفت ضبط الدرام الخلفي."),
    "diag_scen_008": (
        ["thermostat stuck open", "missing or damaged thermostat seal",
         "wrong low-temperature thermostat or cooling fan running constantly"],
        ["ثرموستات فاتح على طول", "جلدة الثرموستات ناقصة أو بايظة", "ثرموستات مش مناسب (حرارته واطية) أو مروحة شغالة على طول"],
        [], None, "شلت حساس الحرارة، وحطيت مكانه ثرموستات مش مناسب أو مروحة شغالة على طول."),
    "diag_scen_009": (
        ["cooling system pressure cap not holding pressure (radiator cap or pressurized reservoir cap, per design)",
         "air trapped in the cooling system", "combustion gases leaking into the coolant (head gasket or similar)"],
        ["غطا الضغط في دورة التبريد مش ماسك ضغط (غطا الرادياتير أو القربة اللي عليها ضغط، حسب التصميم)",
         "هوا محبوس في دورة التبريد", "غازات احتراق بتتسرب لمية التبريد (الجوان أو غيره)"],
        [], "stop_now", "الغطاين بقوا سبب واحد، ثم الهوا، ثم تسرب غازات الاحتراق. والاستعجال «وقّف حالًا»."),
    "diag_scen_013": (
        ["faulty alternator voltage regulator", "faulty voltage sense wire, alternator ground or battery terminal",
         "alternator rectifier diode fault causing charging voltage ripple"],
        ["منظم فولت الدينامو بايظ", "سلك قراءة الفولت أو أرضي الدينامو أو طرف البطارية", "دايودات التقويم في الدينامو بايظة فالشحن بيتذبذب"],
        [], None, "التالت بقى دايودات التقويم بدل «عطل جوه الدينامو»."),
    "diag_scen_016": (
        ["failed starter solenoid", "worn starter motor brushes or armature",
         "high-resistance starter power cable or ground connection"],
        ["أوتوماتيك المارش بايظ", "فحمات أو عضو المارش دايب", "كابل كهربا المارش أو الأرضي فيه مقاومة"],
        ["discharged 12V battery"], None,
        "التالت بقى كابل المارش أو الأرضي، وشلت مفتاح النيوترال. والبطارية ما بقتش من الأسباب المستبعدة."),
    "diag_scen_017": (
        ["damaged transponder chip in the primary key", "primary key registration lost from the immobilizer",
         "weak smart key battery (where the design relies on it at start-up)"],
        ["شريحة المفتاح الأساسي بايظة", "تسجيل المفتاح الأساسي اتمسح من الإيموبلايزر", "بطارية المفتاح الذكي ضعيفة (لو تصميمه بيعتمد عليها في التشغيل)"],
        [], None, "فصلت الشريحة عن التسجيل من غير تكرار، والبطارية بشرط التصميم."),
    "diag_scen_019": (
        ["faulty starter drive Bendix clutch",
         "starter pinion not engaging (shift fork or solenoid not pushing the gear out)", "chipped flywheel ring gear teeth"],
        ["كلتش بندكس المارش بايظ", "ترس المارش مش بيطلع يعشّق (الشوكة أو الأوتوماتيك)", "أسنان طارة الحدافة مكسورة"],
        [], None, "التاني بقى «الترس مش بيعشّق» بدل «الترس قافش»."),
    "diag_scen_023": (
        ["faulty ignition coil assembly that was swapped (the coil, or its boot where it moved with it)"],
        ["مجموعة الموبينة اللي اتنقلت بايظة (الموبينة أو جلدتها لو اتنقلت معاها)"],
        [], "stop_now", "سبب واحد: مجموعة الموبينة المنقولة. والاستعجال بقى «وقّف حالًا» بسبب الرعشة القوية."),
    "diag_scen_025": (
        ["lower-octane fuel than the engine requires", "carbon deposits in the combustion chamber",
         "ignition timing control fault (knock sensor) or EGR fault where fitted"],
        ["بنزين أوكتينه أقل من المطلوب", "كربون في غرفة الاحتراق", "عطل في التحكم في التوقيت (حساس الطرقة) أو الـEGR لو موجود"],
        [], None, "التصفيق وصف مش سبب، فالأول بقى البنزين بس."),
    "diag_scen_031": (
        ["EVAP purge valve stuck open", "saturated charcoal canister"],
        ["بلف تنقية بخار البنزين لازق فاتح", "علبة الفحم متشبعة بنزين"],
        [], None, "شلت بلف تهوية التانك."),
    "diag_scen_034": (
        ["heat-weak electric fuel pump (worn pump motor)", "restricted in-tank fuel strainer or pickup",
         "fuel pump electrical supply fault that shows when hot"],
        ["طلمبة بنزين بتضعف مع السخونة (موتورها دايب)", "مصفاة أو سحبة الطلمبة جوه التانك مسدودة", "عطل في كهربا الطلمبة بيبان مع السخونة"],
        ["faulty fuel level float sensor"], None,
        "دمجت السخونة والتآكل في سبب واحد، وضفت كهربا الطلمبة. والعوامة ما بقتش من الأسباب المستبعدة."),
    "diag_scen_035": (
        ["ruptured fuel pressure regulator diaphragm"],
        ["جلدة منظم ضغط البنزين مقطوعة"],
        [], None, "سبب واحد بس، لأن البنزين في خرطوم الفاكيوم بيثبته."),
    "diag_scen_036": (
        ["catalytic converter clogged (melted or collapsed substrate or deposits)",
         "clogged muffler, resonator or exhaust pipe"],
        ["علبة البيئة مسدودة (الخلية سايحة أو مهبوطة أو رواسب)", "الشكمان أو الرنان أو ماسورة العادم مسدودة"],
        [], None, "سببين بس. التفتفة أو الخليط الغني بقت ملاحظة عن سبب سخونة العلبة، مش سبب."),
    "diag_scen_041": (
        ["failed condenser/radiator cooling fan", "cooling fan relay or fan speed control fault", "blocked AC condenser fins"],
        ["مروحة المكثف والرادياتير بايظة", "ريلاي المروحة أو التحكم في سرعتها", "زعانف المكثف مسدودة"],
        [], None, "المروحة ثم الريلاي ثم الزعانف، وشلت الفريون الناقص."),
    "diag_scen_042": (
        ["clogged cabin air filter", "blocked air duct or frozen evaporator", "weak blower motor or stuck air intake/mode door"],
        ["فلتر التكييف (الصالون) مسدود", "مجرى الهوا مسدود أو الثلاجة متلّجة", "موتور المروحة ضعيف أو بوابة سحب/توزيع الهوا لازقة"],
        ["empty AC refrigerant"], None,
        "بوابة السحب أو التوزيع مكان بوابة الخلط، وضفت ضعف المروحة. والفريون ما بقاش من الأسباب المستبعدة."),
    "diag_scen_043": (
        ["evaporator temperature sensor or compressor cycling control fault",
         "weak airflow across the evaporator (cabin filter or blocked fins)",
         "evaporator pressure upset from low refrigerant charge or an expansion valve fault (per design)"],
        ["حساس حرارة الثلاجة أو التحكم في فصل الكمبروسور", "الهوا اللي بيعدي على الثلاجة ضعيف (الفلتر أو الزعانف)",
         "ضغط الثلاجة مضطرب من نقص الفريون أو بلف التمدد (حسب التصميم)"],
        [], None, "رتبت أسباب تلّج الثلاجة، وشلت «الرطوبة في الفريون»."),
    "diag_scen_045": (
        ["partially clogged heater core", "air pocket trapped in heater core",
         "heater coolant control valve stuck partly closed (where fitted)"],
        ["ردياتير الدفاية مسدود جزئيًا", "هوا محبوس في ردياتير الدفاية", "بلف مية الدفاية لازق نص قفلة (لو موجود)"],
        [], None, "بلف مية الدفاية مكان بوابة الخلط."),
    "diag_scen_046": (
        ["worn outer CV joint"],
        ["كوبلن خارجي متآكل"],
        [], None, "سبب واحد بس: الكوبلن الخارجي، والجلدة المقطوعة عامل تلف مش سبب."),
    "diag_scen_047": (
        ["worn or leaking shock absorbers/struts (loss of damping)"],
        ["المساعدين دايبة أو بتهرّب (فقدت التخميد)"],
        [], "stop_now", "دمجت الأول والتاني، وشلت قواعد المساعد. والاستعجال بقى «وقّف حالًا» علشان بتعوم على السريع."),
    "diag_scen_050": (
        ["worn ball joint", "worn wheel bearing or hub"],
        ["البيضة دايبة", "بلية العجل أو الصرة دايبة"],
        [], None, "سببين رئيسيين من غير ترتيب إلزامي. قاعدة المساعد وجلب المقص بقوا فحص إضافي."),
}

# The owner's second note on 060: two complaints in one. Each part keeps the original words (cut at the
# sentence boundary; the second part takes the lamp's name from the first words), gets its own id, and stays in
# the split the original case was in.
SPLITS: dict[str, list[dict]] = {
    "diag_scen_060": [
        {"id": "diag_scen_060a", "text": ("لمبة ضغط الكاوتش", "بتطفي لوحدها"),
         "expected": ["low cold tire pressure below the door placard", "slow tire leak"],
         "expected_ar": ["ضغط الكاوتش وهو بارد أقل من الملصق", "تهريب بطيء في الكاوتش"],
         "drop": ["punctured tire with large nail"], "safety": "soon"},
        {"id": "diag_scen_060b", "text": ("ولما ركبت استبن", None), "prefix": "لمبة ضغط الكاوتش TPMS: ",
         "expected": ["spare wheel without a TPMS sensor (direct TPMS)", "weak battery in another TPMS wheel sensor"],
         "expected_ar": ["استبن من غير حساس ضغط", "بطارية حساس ضغط تاني ضعيفة"],
         "drop": ["punctured tire with large nail"], "safety": "soon"},
    ],
}

# the owner's second note: these causes count in any order
UNORDERED = {"diag_scen_050"}

CONFIRM = ROOT / "data/eval/diagnosis_v2_owner_confirm.json"


def _cut(text: str, start: str, end: str | None) -> str:
    """The part of the original complaint from `start` to the end of `end` (or to the end of the text)."""
    a = text.index(start)
    b = text.index(end, a) + len(end) if end else len(text)
    part = text[a:b].strip(" ،.")
    if part.startswith("ولما "):
        part = part[len("ولما "):]
        part = "لما " + part
    return part + "."


def _corrected(s: dict, exp: list[str], drop: list[str], urg: str | None) -> dict:
    unknown = set(drop) - {w["cause"] for w in s["wrong_causes"]}
    if unknown:
        raise SystemExit(f"{s['id']}: no ruled-out cause named {unknown}")
    s["expected_causes"] = exp
    s["wrong_causes"] = [w for w in s["wrong_causes"] if w["cause"] not in drop]
    if urg:
        s["safety"] = urg
    return s


def build() -> dict:
    v1 = json.loads(V1.read_text(encoding="utf-8"))
    review = {c["id"]: c for c in json.loads(REVIEW.read_text(encoding="utf-8"))["cases"]}
    confirm = {c["id"]: c for c in json.loads(CONFIRM.read_text(encoding="utf-8"))["cases"]}
    fixes = {i for i, c in review.items() if c["code"] in ("order_wrong", "urgency_wrong", "other_error")}
    keep = {i for i, c in review.items() if c["code"] == "confirmed"}
    if fixes != set(CORRECTIONS) | set(SPLITS) or set(confirm) != fixes:
        raise SystemExit("corrections do not match the owner's two reviews")
    scenarios = []
    for s in v1["scenarios"]:
        if s["id"] not in keep | fixes:
            continue
        note = review[s["id"]]["note"]
        if s["id"] in SPLITS:
            for part in SPLITS[s["id"]]:
                p = _corrected(json.loads(json.dumps(s)), part["expected"], part["drop"], part["safety"])
                p["id"], p["split_from"] = part["id"], s["id"]
                p["complaint_ar"] = part.get("prefix", "") + _cut(s["complaint_ar"], *part["text"])
                p["review"] = {"status": "corrected", "owner_note": note, "confirm": confirm[s["id"]]}
                scenarios.append(p)
            continue
        s = json.loads(json.dumps(s))
        if s["id"] in fixes:
            exp, _, drop, urg, _ = CORRECTIONS[s["id"]]
            s = _corrected(s, exp, drop, urg)
            s["review"] = {"status": "corrected", "owner_note": note, "confirm": confirm[s["id"]]}
        else:
            s["review"] = {"status": "confirmed", "owner_note": note}
        if s["id"] in UNORDERED:
            s["unordered"] = True
        scenarios.append(s)
    for s in scenarios:
        if not s["expected_causes"] or not s["wrong_causes"]:
            raise SystemExit(f"{s['id']}: needs at least one expected and one ruled-out cause")
    return {"dataset": "diagnosis_scenarios_v2", "derived_from": "diagnosis_scenarios_v1.json",
            "v1_sha256": hashlib.sha256(V1.read_bytes()).hexdigest(),
            "kind": "reviewed benchmark, not a blind test",
            "description": "The v1 scenarios the owner kept: 18 confirmed as they were and 22 corrected from his notes "
                           "and his second review (REV-054, 5 Dec 2026); case 060 held two complaints and is split into "
                           "060a and 060b. The developer has read every answer, so a run on this set is a measurement "
                           "against an owner-reviewed reference, not a blind test.",
            "total_scenarios": len(scenarios), "scenarios": scenarios}


def v2_split(v2: dict) -> dict:
    """v1's dev/test membership, with each split part kept where its original case was."""
    split = json.loads(V1_SPLIT.read_text(encoding="utf-8"))
    origin = {s["id"]: s.get("split_from", s["id"]) for s in v2["scenarios"]}
    return {k: [i for i in sorted(origin) if origin[i] in set(split[k])] for k in ("dev", "test")}


def main() -> None:
    v2 = build()
    V2.write_text(json.dumps(v2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    split = v2_split(v2)
    V2_SPLIT.write_text(json.dumps(split, indent=2) + "\n", encoding="utf-8")
    print(f"v2: {v2['total_scenarios']} scenarios {({k: len(v) for k, v in split.items()})}")


if __name__ == "__main__":
    main()
