"""Guided tests with the car parked (owner, 5 Dec 2026: nobody checks a car while driving it, and reading numbers
alone is what any auto-electrician already does; the program has to think with them like a mechanic).

Three checks a mechanic does by hand, turned into steps the owner follows on the screen while the car stands still:

* ``charging``: the battery with the engine off, then the alternator at idle, then at idle with the big loads on.
* ``warmup``: the coolant temperature from a cold start at idle: does it reach working temperature, does it stop low
  (thermostat stuck open), does it run too hot.
* ``fuel_trim``: the engine's fuel correction at idle and held at 2500 rpm. Lean at idle that improves with rpm points
  to air leaking in; lean at both points to fuel delivery; rich at both to too much fuel.

Pure logic: samples in, a verdict out. The limits are generic published values, not this car maker's, and every
verdict says so (``GENERIC_NOTE``). A step whose condition was not held (rpm out of range, engine warm for the cold
test) gives "unclear", never a pass or a fault.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from statistics import median

# Where each limit comes from. Published service-trade values; they differ a little between sources, so the
# program uses the wider one and says the limit is generic.
SOURCES = {
    "battery": "https://aa1car.com/library/charging_checks.htm",
    "charging": "https://www.autozone.com/diy/alternator/how-to-test-the-alternator-and-charging-system",
    "smart_charging": "https://www.tirereview.com/vehicle-modern-charging-systems/",
    "warmup": "https://www.denso-am.eu/news/thermostat-diagnosis-how-to-spot-the-fault-before-overheating-starts",
    "ect_plateau": "https://www.kbb.com/obd-ii/p0128",
    "fuel_trim": "https://www.vehicleservicepros.com/industry-news/article/53089875/fuel-trim-finding-a-vacuum-leak-and-performance-issues-using-fuel-trim-data-2018-02-15",
    "fuel_trim_points": "https://open-exam-prep.com/study-guides/ase-l1/im-failure-diagnosis/fuel-trim-codes",
}

# Battery and charging (V). Resting below about 12.2 V is a low charge (aa1car); a charging system sits roughly
# 13.5-14.7 V (AutoZone), and if the running voltage stays at the resting level the alternator is not charging.
REST_LOW_V = 12.2
REST_OK_V = 12.4
CHARGE_MIN_RISE_V = 0.3          # running minus resting: below this, nothing is charging
CHARGE_LOW_V = 13.5
CHARGE_HIGH_V = 14.7
OVERCHARGE_V = 15.0
# Warm-up (degC). Working temperature about 90-105 degC (Denso); a thermostat stuck open often levels off near
# 65 degC (150 degF, KBB P0128 page).
COLD_START_MAX_C = 50.0
WARM_C = 85.0
HOT_C = 105.0
PLATEAU_MAX_RISE_C = 2.0         # rise over the last PLATEAU_WINDOW_S: below this, the temperature has levelled off
PLATEAU_WINDOW_S = 180
# Fuel trim (%, short + long term). Sources put "ideal" within +-5 % and "lean at both points" above +15 %; the
# program calls up to +-10 % normal, between those two, and needs the two points to differ by TRIM_IMPROVE_PCT.
TRIM_NORMAL_PCT = 10.0
TRIM_LEAN_BOTH_PCT = 15.0
TRIM_IMPROVE_PCT = 5.0
WARM_FOR_TRIM_C = 75.0

MIN_HELD = 0.6                   # share of a step's samples that must meet its condition
MOVING_KMH = 0.0                 # any speed above this is a moving car (REV-073): these tests are for a parked car
ENGINE_OFF_RPM = 0.0             # only 0 rpm is "engine off"; any rotation is running, a missing rpm is unknown
#                                  (REV-074, Codex MSG-045: no general rpm limit proves a running engine)
SPEED_COVER = 0.9                # share of a step's samples that must carry a speed to confirm "parked" (REV-073)

GENERIC_NOTE = ("الحدود دي قيم عامة من مراجع الصيانة، مش من دليل عربيتك.",
                "These limits are generic service values, not your car maker's.")


@dataclass(frozen=True)
class Step:
    key: str
    say: tuple[str, str]                   # what the owner does now (Arabic, English)
    seconds: int                           # how long the step runs
    held: Callable[[dict], bool]           # is the step being done in this sample
    needs: tuple[str, ...]                 # readings the step uses


@dataclass
class Verdict:
    test: str
    status: str                            # ok / attention / problem / unclear / not_supported
    say: tuple[str, str]
    tell_mechanic: tuple[str, str] = ("", "")
    numbers: dict = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)
    note: tuple[str, str] = GENERIC_NOTE


# A finished test travels to the mechanic as a note on the live snapshot (app/pages/live_dialog.py), in English
# like the rest of its evidence; ai/mechanic.py picks the notes out by this prefix.
EVIDENCE_PREFIX = "Guided parked test"
STATUS_EN = {"ok": "OK", "attention": "Needs attention", "problem": "Problem found", "unclear": "Unclear",
             "not_supported": "Not supported"}


def evidence_line(v: Verdict) -> str:
    return f"{EVIDENCE_PREFIX} '{title(v.test)[1]}': {STATUS_EN[v.status]}. {v.say[1]}"


def _engine_off(s: dict) -> bool:
    return s.get("rpm") is None or s["rpm"] < 100


def _idle(s: dict) -> bool:
    return s.get("rpm") is not None and 500 <= s["rpm"] <= 1200


def _rpm_2500(s: dict) -> bool:
    return s.get("rpm") is not None and 2200 <= s["rpm"] <= 2800


TESTS: dict[str, tuple[tuple[str, str], list[Step]]] = {
    "charging": (("البطارية والدينامو", "Battery and alternator"), [
        Step("rest", ("دوّر المفتاح على ON من غير ما تدوّر الموتور، وطفّي النور والتكييف.",
                      "Turn the key to ON without starting the engine; lights and A/C off."),
             15, _engine_off, ("control_module_voltage",)),
        Step("idle", ("دوّر الموتور وسيبه على السلانسيه، من غير ما تدوس بنزين.",
                      "Start the engine and leave it idling; do not press the accelerator."),
             30, _idle, ("control_module_voltage", "rpm")),
        Step("loads", ("وهو دايِر: شغّل النور العالي والتكييف على الآخر وتسخين الإزاز الخلفي.",
                       "Engine idling: switch on high beams, A/C at full and the rear window heater."),
             30, _idle, ("control_module_voltage", "rpm")),
    ]),
    "warmup": (("التسخين والثرموستات", "Warm-up and thermostat"), [
        Step("warm", ("ابدأ والموتور بارد (ما اشتغلش من ساعتين على الأقل). دوّره وسيبه على السلانسيه لحد 15 دقيقة.",
                      "Start from cold (engine off for at least two hours) and let it idle for up to 15 minutes."),
             900, _idle, ("coolant_temp_c", "rpm")),
    ]),
    "fuel_trim": (("خليط البنزين والهوا", "Fuel mixture (fuel trim)"), [
        Step("idle", ("الموتور سخن: سيبه على السلانسيه دقيقة، والتكييف مقفول.",
                      "Engine warm: let it idle for one minute with the A/C off."),
             60, _idle, ("short_fuel_trim_pct", "long_fuel_trim_pct", "rpm", "coolant_temp_c")),
        Step("rpm_2500", ("دوس بنزين بهدوء لحد ما العداد يقف على 2500 لفة، وثبّت دقيقة.",
                          "Press the accelerator gently to hold 2500 rpm for one minute."),
             60, _rpm_2500, ("short_fuel_trim_pct", "long_fuel_trim_pct", "rpm")),
    ]),
}


def title(test: str) -> tuple[str, str]:
    return TESTS[test][0]


def steps(test: str) -> list[Step]:
    return TESTS[test][1]


def _held(step: Step, samples: list[dict]) -> list[dict]:
    """The samples where the step was really being done and every reading it needs was there."""
    return [s for s in samples if step.held(s) and all(s.get(k) is not None for k in step.needs)]


_READING_NAMES = {"control_module_voltage": ("فولت وحدة التحكم", "control-module voltage"),
                  "coolant_temp_c": ("حرارة مية الموتور", "coolant temperature"),
                  "short_fuel_trim_pct": ("تصحيح البنزين اللحظي", "short-term fuel trim"),
                  "long_fuel_trim_pct": ("تصحيح البنزين الطويل", "long-term fuel trim"),
                  "rpm": ("لفات الموتور", "engine rpm")}


def _missing(test: str, samples_by_step: dict[str, list[dict]]) -> list[str]:
    """Readings a step needs that the car never sent in that step (not supported, or never answered)."""
    out = []
    for step in steps(test):
        got = samples_by_step.get(step.key, [])
        for k in step.needs:
            if k == "rpm" and step.held is _engine_off:
                continue                   # engine off: no rpm reply is expected
            if k not in out and got and all(s.get(k) is None for s in got):
                out.append(k)
    return out


def _not_supported(test: str, missing: list[str]) -> Verdict:
    ar = "، ".join(_READING_NAMES.get(k, (k, k))[0] for k in missing)
    en = ", ".join(_READING_NAMES.get(k, (k, k))[1] for k in missing)
    return Verdict(test, "not_supported", (f"العربية ما بعتتش: {ar}. الاختبار ده مش هينفع عليها بالوصلة دي.",
                                           f"The car did not send: {en}. This test cannot run on it with this adapter."))


def _step_values(test: str, samples_by_step: dict[str, list[dict]]):
    """Held samples per step, or the verdict that stops the test (missing readings, step not held)."""
    missing = _missing(test, samples_by_step)
    if missing:
        return None, _not_supported(test, missing)
    held = {}
    for step in steps(test):
        got = samples_by_step.get(step.key, [])
        ok = _held(step, got)
        if not got or len(ok) < max(3, MIN_HELD * len(got)):
            return None, Verdict(test, "unclear", (
                f"الخطوة «{step.say[0]}» ما اتعملتش زي المطلوب ({len(ok)} قراءة صح من {len(got)}). أعِد الاختبار.",
                f"The step \"{step.say[1]}\" was not held ({len(ok)} good samples of {len(got)}). Run the test again."),
                numbers={"step": step.key})
        held[step.key] = ok
    return held, None


def _moving(test: str, speed: float) -> Verdict:
    return Verdict(test, "unclear", (
        f"العربية اتحركت أثناء الاختبار (السرعة وصلت {speed:g} كم/س). الاختبارات دي والعربية راكنة بس. اركن وأعِد.",
        (f"The car moved during the test (speed reached {speed:g} km/h). These tests are for a parked car only. "
         "Park and run it again.")), numbers={"speed_kmh": speed})


def _hot(test: str, temp: float) -> Verdict:
    return Verdict(test, "problem", (
        f"حرارة مية الموتور {temp:g} درجة والموتور دايِر، ودي أعلى من الطبيعي. وقّف الموتور دلوقتي وما تكملش.",
        f"Coolant is at {temp:g} degC with the engine running, above normal. Stop the engine now; do not go on."),
        ("الحرارة عدّت 105 والموتور دايِر. افحص المروحة ومستوى المية والثرموستات.",
         "Coolant above 105 degC with the engine running: check the fan, coolant level and thermostat."),
        {"coolant_c": temp}, [SOURCES["warmup"], SOURCES["ect_plateau"]])


def _hot_unknown(test: str, temp: float) -> Verdict:
    return Verdict(test, "unclear", (
        (f"حرارة مية الموتور {temp:g} درجة، والعربية ما بعتتش اللفات، فالبرنامج مش عارف الموتور دايِر ولا لأ. "
         "لو دايِر وقّفه دلوقتي، واستنى لما يبرد قبل ما تعيد الاختبار."),
        (f"Coolant is at {temp:g} degC and the car sent no rpm, so the program cannot tell whether the engine is "
         "running. If it is, stop it now, and let it cool before running the test again.")),
        ("الحرارة عدّت 105. افحص المروحة ومستوى المية والثرموستات.",
         "Coolant above 105 degC: check the fan, coolant level and thermostat."),
        {"coolant_c": temp, "engine": "unknown"}, [SOURCES["warmup"], SOURCES["ect_plateau"]])


def _danger(test: str, s: dict) -> Verdict | None:
    """A sample that ends any test at once: the car is moving, or the coolant is too hot with the engine running
    or with its state unknown. Only an engine reporting 0 rpm counts as off (heat soak after a drive is normal)."""
    speed, temp, rpm = s.get("speed_kmh"), s.get("coolant_temp_c"), s.get("rpm")
    if speed is not None and speed > MOVING_KMH:
        return _moving(test, speed)
    if temp is not None and temp > HOT_C:
        if rpm is None:
            return _hot_unknown(test, temp)
        if rpm > ENGINE_OFF_RPM:
            return _hot(test, temp)
    return None


NO_SPEED = ("العربية ما بعتتش السرعة، فالبرنامج ما قدرش يتأكد إنها كانت واقفة.",
            "The car sent no speed, so the program could not confirm it was parked.")


def _speed_gaps(test: str, samples_by_step: dict[str, list[dict]]) -> list[Step]:
    """Steps where too few samples carried a speed to show the car stayed parked through them (REV-073)."""
    gaps = []
    for step in steps(test):
        got = samples_by_step.get(step.key, [])
        if got and sum(s.get("speed_kmh") is not None for s in got) < SPEED_COVER * len(got):
            gaps.append(step)
    return gaps


def evaluate(test: str, samples_by_step: dict[str, list[dict]]) -> Verdict:
    """``samples_by_step``: step key -> samples (dicts of reading -> value, one per second, with ``t_s``)."""
    if test not in TESTS:
        raise ValueError(f"unknown guided test: {test}")
    every = sorted((s for got in samples_by_step.values() for s in got), key=lambda s: s.get("t_s", 0.0))
    for s in every:
        stop = _danger(test, s)
        if stop is not None:
            return stop
    held, stop = _step_values(test, samples_by_step)
    if stop is not None:
        return stop
    v = {"charging": _charging, "warmup": _warmup, "fuel_trim": _fuel_trim}[test](held)
    # REV-073: a missing speed is not a zero speed. The result stands, and says in which steps "parked" was not
    # confirmed, so a speed that dropped out mid-step is not hidden by one zero earlier in the session.
    gaps = _speed_gaps(test, samples_by_step)
    if v.status in ("ok", "attention", "problem") and gaps:
        ar = "، ".join(f"«{g.say[0]}»" for g in gaps)
        en = ", ".join(f'"{g.say[1]}"' for g in gaps)
        v.say = (f"{v.say[0]} {NO_SPEED[0]} (في خطوة {ar})", f"{v.say[1]} {NO_SPEED[1]} (in step {en})")
        v.numbers["parked"] = "not_confirmed"
        v.numbers["speed_missing_steps"] = [g.key for g in gaps]
    return v


def _med(samples: list[dict], key: str) -> float:
    return round(median(s[key] for s in samples), 2)


def _charging(held: dict) -> Verdict:
    rest, idle, loads = (_med(held[k], "control_module_voltage") for k in ("rest", "idle", "loads"))
    nums = {"rest_v": rest, "idle_v": idle, "loads_v": loads}
    src = [SOURCES["battery"], SOURCES["charging"], SOURCES["smart_charging"]]
    if idle > OVERCHARGE_V or loads > OVERCHARGE_V:
        top = max(idle, loads)
        return Verdict("charging", "problem", (
            f"الفولت والموتور دايِر عالي ({top} فولت). منظّم الدينامو ممكن يكون بايظ، وده بيأذي البطارية والكهربا.",
            (f"Running voltage is high ({top} V). The alternator regulator may be faulty; this harms the battery and "
            "electrics.")),
            ("الفولت والموتور دايِر فوق 15. افحص منظّم الدينامو.", "Running voltage above 15 V: check the alternator regulator."),
            nums, src)
    if idle - rest < CHARGE_MIN_RISE_V:
        return Verdict("charging", "problem", (
            f"الفولت ما زادش لما الموتور دار ({rest} طافي، {idle} دايِر). الدينامو غالبًا مش بيشحن.",
            (f"The voltage did not rise with the engine running ({rest} V off, {idle} V running). The alternator is "
            "probably not charging.")),
            ("الدينامو مش بيشحن: الفولت دايِر زي ما هو طافي. افحص الدينامو والسير والفيوز.",
             "Alternator not charging: running voltage equals resting. Check the alternator, belt and fuse."), nums, src)
    if loads - rest < CHARGE_MIN_RISE_V:
        return Verdict("charging", "problem", (
            f"مع النور والتكييف الفولت نزل لمستوى الموتور الطافي ({loads} فولت). الدينامو مش ملاحق على الحِمل.",
            f"With the loads on, the voltage fell to the resting level ({loads} V). The alternator cannot keep up."),
            ("الدينامو مش ملاحق على الحِمل: الفولت بالنور والتكييف بقى زي الموتور الطافي.",
             "Alternator cannot keep up: with loads on the voltage dropped to resting level."), nums, src)
    notes_ar, notes_en, status = [], [], "ok"
    if rest < REST_LOW_V:
        status = "attention"
        notes_ar.append(f"البطارية والموتور طافي واطية ({rest} فولت)، يعني مش مشحونة كويس أو تعبانة.")
        notes_en.append(f"The battery is low with the engine off ({rest} V): not well charged, or worn.")
    elif rest < REST_OK_V:
        notes_ar.append(f"البطارية والموتور طافي {rest} فولت، والمفتاح على ON بيسحب شوية، فده مقبول.")
        notes_en.append(f"Battery {rest} V with the key ON (which draws a little): acceptable.")
    if idle < CHARGE_LOW_V:
        if status == "ok":
            status = "attention"
        notes_ar.append(f"الشحن على السلانسيه {idle} فولت، أقل من المعتاد (13.5). عربيات كتير جديدة بتقلّل الشحن قصد "
                        "علشان توفّر بنزين، فده مش عطل لوحده.")
        notes_en.append(f"Charging at idle is {idle} V, under the usual 13.5 V. Many recent cars lower it on purpose to "
                        "save fuel, so this alone is not a fault.")
    if status == "ok":
        notes_ar.append(f"البطارية {rest} فولت، والدينامو بيشحن ({idle} فولت، و{loads} بالحِمل). ده طبيعي.")
        notes_en.append(f"Battery {rest} V; the alternator charges ({idle} V, {loads} V with loads). Normal.")
    tell = ("", "") if status == "ok" else (
        f"البطارية طافي {rest} فولت، ودايِر {idle}، وبالحِمل {loads}. محتاج اختبار بطارية بجهاز.",
        f"Battery {rest} V off, {idle} V running, {loads} V with loads. Needs a battery load test.")
    return Verdict("charging", status, (" ".join(notes_ar), " ".join(notes_en)), tell, nums, src)


def _warmup(held: dict) -> Verdict:
    s = sorted(held["warm"], key=lambda x: x["t_s"])
    start, peak, end = s[0]["coolant_temp_c"], max(x["coolant_temp_c"] for x in s), s[-1]["coolant_temp_c"]
    nums = {"start_c": start, "peak_c": peak, "end_c": end, "minutes": round((s[-1]["t_s"] - s[0]["t_s"]) / 60, 1)}
    src = [SOURCES["warmup"], SOURCES["ect_plateau"]]
    if peak > HOT_C:
        return Verdict("warmup", "problem", (
            f"الحرارة وصلت {peak} درجة وهي واقفة على السلانسيه. ده أعلى من الطبيعي، وقّف الموتور وما تكملش.",
            f"The temperature reached {peak} degC at idle. That is above normal: stop the engine."),
            ("الحرارة بتعلى فوق 105 على السلانسيه. افحص المروحة والمية والثرموستات.",
             "Coolant above 105 degC at idle: check the fan, coolant level and thermostat."), nums, src)
    if start > COLD_START_MAX_C:
        return Verdict("warmup", "unclear", (
            f"الموتور كان سخن من الأول ({start} درجة). الاختبار ده لازم يبدأ والموتور بارد.",
            f"The engine was already warm ({start} degC). This test must start from cold."), numbers=nums)
    if peak >= WARM_C:
        minutes = next(round((x["t_s"] - s[0]["t_s"]) / 60, 1) for x in s if x["coolant_temp_c"] >= WARM_C)
        nums["minutes_to_warm"] = minutes
        return Verdict("warmup", "ok", (
            f"الموتور سخن طبيعي: من {start} لـ{peak} درجة، ووصل للحرارة الشغالة بعد {minutes} دقيقة.",
            f"Normal warm-up: from {start} to {peak} degC, working temperature after {minutes} min."),
            numbers=nums, sources=src)
    late = [x for x in s if x["t_s"] >= s[-1]["t_s"] - PLATEAU_WINDOW_S]
    long_enough = s[-1]["t_s"] - s[0]["t_s"] >= PLATEAU_WINDOW_S * 2
    if long_enough and late[-1]["coolant_temp_c"] - late[0]["coolant_temp_c"] < PLATEAU_MAX_RISE_C:
        return Verdict("warmup", "problem", (
            (f"الحرارة وقفت عند {end} درجة ومش بتطلع، وده أقل من الحرارة الشغالة (حوالي 90). غالبًا الثرموستات فاتح على طول. "
            "قارن بعدّاد الحرارة اللي في التابلوه، لأن حسّاس الحرارة نفسه ممكن يكون هو الغلطان."),
            (f"The temperature levelled off at {end} degC, under working temperature (about 90). The thermostat is probably "
            "stuck open. Compare with the dashboard gauge: the sensor itself can be wrong.")),
            (f"الموتور مش بيوصل للحرارة الشغالة (وقف عند {end} درجة). افحص الثرموستات وحسّاس الحرارة.",
             (f"Engine does not reach working temperature (levels off at {end} degC). Check the thermostat and the "
             "coolant temperature sensor.")), nums, src)
    return Verdict("warmup", "unclear", (
        f"الحرارة لسه بتطلع ({end} درجة) والوقت خلص. في الجو البارد التسخين على السلانسيه بيطوّل. كمّل وأعِد القراءة.",
        (f"Still warming ({end} degC) when the time ran out; idling warms slowly in cold weather. Keep it running and "
        "check again.")), numbers=nums, sources=src)


def _fuel_trim(held: dict) -> Verdict:
    warm = _med(held["idle"], "coolant_temp_c")
    idle = round(_med(held["idle"], "short_fuel_trim_pct") + _med(held["idle"], "long_fuel_trim_pct"), 1)
    high = round(_med(held["rpm_2500"], "short_fuel_trim_pct") + _med(held["rpm_2500"], "long_fuel_trim_pct"), 1)
    nums = {"idle_total_pct": idle, "rpm2500_total_pct": high, "coolant_c": warm}
    src = [SOURCES["fuel_trim"], SOURCES["fuel_trim_points"]]
    if warm < WARM_FOR_TRIM_C:
        return Verdict("fuel_trim", "unclear", (
            f"الموتور لسه بارد ({warm} درجة)، والتصحيح والموتور بارد مش بيتقري. سخّنه الأول وأعِد.",
            f"The engine is still cold ({warm} degC); trims are not read cold. Warm it up and run again."), numbers=nums)
    if idle > TRIM_NORMAL_PCT and high <= TRIM_NORMAL_PCT and idle - high >= TRIM_IMPROVE_PCT:
        return Verdict("fuel_trim", "problem", (
            (f"الموتور بيزوّد بنزين على السلانسيه (+{idle}%) وبيتظبط على 2500 (+{high}%). ده شكل هوا داخل من برّه "
            "(تهريب فاكيوم): خرطوم مشروخ أو جوان المنيفولد."),
            (f"The engine adds fuel at idle (+{idle}%) and recovers at 2500 rpm (+{high}%): the pattern of air leaking in "
            "(vacuum leak), such as a cracked hose or intake gasket.")),
            (f"تصحيح البنزين +{idle}% على السلانسيه و+{high}% على 2500. شاكك في تهريب فاكيوم، اعمل اختبار دخان.",
             f"Fuel trim +{idle}% at idle, +{high}% at 2500 rpm. Suspect a vacuum leak: do a smoke test."), nums, src)
    if idle > TRIM_LEAN_BOTH_PCT and high > TRIM_LEAN_BOTH_PCT:
        return Verdict("fuel_trim", "problem", (
            (f"الموتور بيزوّد بنزين على السلانسيه وعلى 2500 (+{idle}% و+{high}%). ده بيشاور على قلة بنزين: طلمبة ضعيفة أو "
            "فلتر مسدود أو رشاشات، أو حسّاس الهوا (MAF) متّسخ."),
            (f"The engine adds fuel at idle and at 2500 rpm (+{idle}%, +{high}%): fuel delivery (weak pump, clogged "
            "filter or injectors) or a dirty MAF sensor.")),
            (f"تصحيح البنزين +{idle}% و+{high}%. افحص ضغط البنزين وحسّاس الهوا.",
             f"Fuel trim +{idle}% and +{high}%. Check fuel pressure and the MAF sensor."), nums, src)
    if idle < -TRIM_NORMAL_PCT and high < -TRIM_NORMAL_PCT:
        return Verdict("fuel_trim", "problem", (
            (f"الموتور بيقلّل بنزين على السلانسيه وعلى 2500 ({idle}% و{high}%). فيه بنزين زيادة: رشاش بيهرّب، أو ضغط "
            "بنزين عالي، أو حسّاس."),
            (f"The engine removes fuel at idle and at 2500 rpm ({idle}%, {high}%): too much fuel (leaking injector, "
            "high fuel pressure, or a sensor).")),
            (f"تصحيح البنزين {idle}% و{high}%، يعني غني. افحص الرشاشات وضغط البنزين.",
             f"Fuel trim {idle}% and {high}% (rich). Check the injectors and fuel pressure."), nums, src)
    if abs(idle) <= TRIM_NORMAL_PCT and abs(high) <= TRIM_NORMAL_PCT:
        return Verdict("fuel_trim", "ok", (
            f"خليط البنزين والهوا طبيعي: التصحيح {idle}% على السلانسيه و{high}% على 2500.",
            f"Normal mixture: trim {idle}% at idle and {high}% at 2500 rpm."), numbers=nums, sources=src)
    return Verdict("fuel_trim", "attention", (
        f"التصحيح برّه الطبيعي في نقطة بس ({idle}% على السلانسيه، {high}% على 2500)، ومش بيطابق شكل عطل معروف.",
        (f"The trim is outside normal at one point only ({idle}% at idle, {high}% at 2500 rpm) and matches no known "
        "pattern.")),
        (f"تصحيح البنزين {idle}% على السلانسيه و{high}% على 2500.", f"Fuel trim {idle}% at idle, {high}% at 2500 rpm."),
        nums, src)


class GuidedRun:
    """Feeds live readings into a test step by step: each step runs for its seconds, then the next starts."""

    def __init__(self, test: str):
        if test not in TESTS:
            raise ValueError(f"unknown guided test: {test}")
        self.test = test
        self.index = 0
        self.step_start: float | None = None
        self.samples: dict[str, list[dict]] = {s.key: [] for s in steps(test)}
        self.verdict: Verdict | None = None

    @property
    def step(self) -> Step | None:
        all_steps = steps(self.test)
        return all_steps[self.index] if self.index < len(all_steps) else None

    def remaining_s(self, t_s: float) -> int:
        if self.step is None:
            return 0
        if self.step_start is None:
            return self.step.seconds
        return max(0, round(self.step.seconds - (t_s - self.step_start)))

    def watch(self, values: dict) -> bool:
        """A reading while the owner gets a step ready (it is not counted): a moving car or an engine running too
        hot still ends the test at once. True when the test has ended."""
        if self.verdict is None and self.step is not None:
            stop = _danger(self.test, values)
            if stop is not None:
                self.verdict, self.index, self.step_start = stop, len(steps(self.test)), None
        return self.verdict is not None

    def feed(self, t_s: float, values: dict) -> None:
        """One sample (seconds, readings). Moves to the next step when this one's time is up; the last step ends
        the test with a verdict. A warm-up that already reached working temperature ends early, and a moving car or
        an engine running too hot ends any test at once (REV-073, REV-074)."""
        step = self.step
        if step is None:
            return
        if self.watch(values):
            return
        if self.step_start is None:
            self.step_start = t_s
        self.samples[step.key].append({"t_s": t_s, **values})
        warm_done = (self.test == "warmup" and values.get("coolant_temp_c") is not None
                     and values["coolant_temp_c"] >= WARM_C and t_s - self.step_start >= 60)
        if t_s - self.step_start >= step.seconds or warm_done:
            self.next_step()

    def next_step(self) -> None:
        self.index += 1
        self.step_start = None
        if self.step is None:
            self.verdict = evaluate(self.test, self.samples)
