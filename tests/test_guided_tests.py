"""Guided parked-car tests (core/guided_tests.py): each known fault pattern gives its verdict, and a step that was
not done, a missing reading or a warm engine gives "unclear" or "not supported", never a pass or a fault."""
import pytest

from core import guided_tests as g


def _run(n, **values):
    """n one-second samples with the given constant readings (a callable value gets the sample index)."""
    return [{"t_s": float(i), **{k: (v(i) if callable(v) else v) for k, v in values.items()}} for i in range(n)]


def _charging(rest, idle, loads):
    return {"rest": _run(15, control_module_voltage=rest),
            "idle": _run(30, rpm=750, control_module_voltage=idle),
            "loads": _run(30, rpm=780, control_module_voltage=loads)}


@pytest.mark.parametrize("rest, idle, loads, status, words", [
    (12.6, 14.2, 13.9, "ok", "طبيعي"),
    (12.5, 12.55, 12.5, "problem", "مش بيشحن"),            # running voltage stays at the resting level
    (12.6, 15.4, 15.2, "problem", "منظّم"),                 # overcharging
    (12.6, 14.1, 12.7, "problem", "مش ملاحق"),              # loads pull it back to resting
    (12.6, 13.1, 13.0, "attention", "بتقلّل الشحن"),         # smart charging: low but rising, not called a fault
    (11.9, 14.2, 13.9, "attention", "واطية"),               # weak battery, good alternator
])
def test_charging_patterns(rest, idle, loads, status, words):
    v = g.evaluate("charging", _charging(rest, idle, loads))
    assert v.status == status, v
    assert words in v.say[0], v.say[0]
    assert v.note == g.GENERIC_NOTE and (status == "ok" or v.tell_mechanic[0])


def test_warmup_normal_stuck_open_hot_and_already_warm():
    normal = g.evaluate("warmup", {"warm": _run(600, rpm=800, coolant_temp_c=lambda i: min(30 + i * 0.12, 92))})
    assert normal.status == "ok" and normal.numbers["minutes_to_warm"] is not None
    stuck = g.evaluate("warmup", {"warm": _run(900, rpm=800, coolant_temp_c=lambda i: min(25 + i * 0.15, 66))})
    assert stuck.status == "problem" and "الثرموستات" in stuck.say[0] and "التابلوه" in stuck.say[0]
    hot = g.evaluate("warmup", {"warm": _run(600, rpm=800, coolant_temp_c=lambda i: 30 + i * 0.14)})
    assert hot.status == "problem" and "وقّف الموتور" in hot.say[0]
    # Started warm and stays at 70: without the cold-start guard this would read as a stuck-open thermostat.
    warm = g.evaluate("warmup", {"warm": _run(600, rpm=800, coolant_temp_c=70.0)})
    assert warm.status == "unclear" and "سخن من الأول" in warm.say[0], warm.say[0]
    still_rising = g.evaluate("warmup", {"warm": _run(900, rpm=800, coolant_temp_c=lambda i: 10 + i * 0.07)})
    assert still_rising.status == "unclear"


def _trims(idle_total, high_total, coolant=90):
    return {"idle": _run(60, rpm=760, coolant_temp_c=coolant, short_fuel_trim_pct=idle_total / 2,
                         long_fuel_trim_pct=idle_total / 2),
            "rpm_2500": _run(60, rpm=2500, coolant_temp_c=coolant, short_fuel_trim_pct=high_total / 2,
                             long_fuel_trim_pct=high_total / 2)}


@pytest.mark.parametrize("idle, high, status, words", [
    (3, 2, "ok", "طبيعي"),
    (18, 4, "problem", "تهريب فاكيوم"),        # lean at idle, recovers with rpm
    (20, 19, "problem", "طلمبة"),              # lean at both points
    (-16, -14, "problem", "بنزين زيادة"),       # rich at both points
    (12, 9, "attention", "نقطة بس"),           # out at one point, no known pattern
])
def test_fuel_trim_patterns(idle, high, status, words):
    v = g.evaluate("fuel_trim", _trims(idle, high))
    assert v.status == status, v
    assert words in v.say[0], v.say[0]


def test_fuel_trim_on_a_cold_engine_is_unclear_not_a_fault():
    v = g.evaluate("fuel_trim", _trims(18, 4, coolant=40))
    assert v.status == "unclear" and "بارد" in v.say[0]


def test_a_reading_the_car_never_sends_says_not_supported_by_name():
    samples = _trims(3, 2)
    for step in samples.values():
        for s in step:
            s["long_fuel_trim_pct"] = None
    v = g.evaluate("fuel_trim", samples)
    assert v.status == "not_supported" and "تصحيح البنزين الطويل" in v.say[0]


def test_a_step_not_held_is_unclear_never_pass_or_fault():
    samples = _trims(18, 4)
    samples["rpm_2500"] = _run(60, rpm=1500, coolant_temp_c=90, short_fuel_trim_pct=2, long_fuel_trim_pct=2)
    v = g.evaluate("fuel_trim", samples)
    assert v.status == "unclear" and v.numbers["step"] == "rpm_2500"
    engine_running_at_rest = _charging(12.6, 14.2, 13.9)
    engine_running_at_rest["rest"] = _run(15, rpm=800, control_module_voltage=14.1)
    assert g.evaluate("charging", engine_running_at_rest).status == "unclear"


def test_guided_run_walks_the_steps_and_ends_with_a_verdict():
    run = g.GuidedRun("charging")
    assert run.step.key == "rest" and run.remaining_s(0) == 15
    t = 0.0
    for key, values in (("rest", {"control_module_voltage": 12.6}),
                        ("idle", {"rpm": 750, "control_module_voltage": 14.2}),
                        ("loads", {"rpm": 760, "control_module_voltage": 13.9})):
        assert run.step.key == key
        for _ in range(g.steps("charging")[run.index].seconds + 1):
            run.feed(t, values)
            t += 1.0
    assert run.step is None and run.verdict is not None and run.verdict.status == "ok"


def test_guided_warmup_ends_early_once_warm():
    run = g.GuidedRun("warmup")
    for i in range(900):
        run.feed(float(i), {"rpm": 800, "coolant_temp_c": min(30 + i * 0.2, 90)})
        if run.verdict is not None:
            break
    assert run.verdict is not None and run.verdict.status == "ok" and i < 900 - 1


def test_every_limit_has_a_source_and_every_step_says_what_to_do_in_both_languages():
    for test in g.TESTS:
        assert all(s.say[0] and s.say[1] and s.seconds > 0 for s in g.steps(test))
    assert all(u.startswith("https://") for u in g.SOURCES.values())


def test_a_moving_car_never_passes_a_parked_test_rev073():
    """REV-073: Codex's case, 61 s at 750 rpm then 61 s at 2500 rpm, 90 degC, normal trims, at 50 km/h."""
    run = g.GuidedRun("fuel_trim")
    t = 0.0
    for rpm in (750, 2500):
        for _ in range(61):
            run.feed(t, {"rpm": rpm, "speed_kmh": 50.0, "coolant_temp_c": 90.0, "short_fuel_trim_pct": 1.0,
                         "long_fuel_trim_pct": 1.0})
            t += 1.0
    assert run.verdict is not None and run.verdict.status == "unclear" and "اتحركت" in run.verdict.say[0]
    assert t == 61.0 * 2 and run.verdict.numbers["speed_kmh"] == 50.0
    # It ends at the first moving sample, not after the timer.
    early = g.GuidedRun("charging")
    early.feed(0.0, {"control_module_voltage": 12.6, "speed_kmh": 0.0})
    early.feed(1.0, {"control_module_voltage": 12.6, "speed_kmh": 8.0})
    assert early.verdict is not None and early.verdict.status == "unclear" and early.step is None
    # Moving while the owner gets the step ready ends it too.
    waiting = g.GuidedRun("charging")
    assert waiting.watch({"speed_kmh": 20.0}) and waiting.verdict.status == "unclear"


def test_no_speed_reading_is_not_called_parked_rev073():
    with_speed = _trims(3, 2)
    for step in with_speed.values():
        for s in step:
            s["speed_kmh"] = 0.0
    confirmed = g.evaluate("fuel_trim", with_speed)
    assert confirmed.status == "ok" and "parked" not in confirmed.numbers and "السرعة" not in confirmed.say[0]
    unknown = g.evaluate("fuel_trim", _trims(3, 2))              # the car never sent a speed
    assert unknown.status == "ok" and unknown.numbers["parked"] == "not_confirmed"
    assert g.NO_SPEED[0] in unknown.say[0] and g.NO_SPEED[1] in unknown.say[1]


def test_a_dangerous_temperature_ends_the_test_at_once_rev074():
    """REV-074: Codex's case, 120 degC at 800 rpm, parked, from the first sample."""
    run = g.GuidedRun("warmup")
    run.feed(0.0, {"rpm": 800, "coolant_temp_c": 120.0, "speed_kmh": 0.0})
    assert run.verdict is not None and run.verdict.status == "problem" and "وقّف الموتور" in run.verdict.say[0]
    assert run.remaining_s(1.0) == 0 and run.step is None
    for test in ("fuel_trim", "charging"):                       # any test that reads the temperature
        other = g.GuidedRun(test)
        assert other.watch({"rpm": 800, "coolant_temp_c": 110.0}) and other.verdict.status == "problem"
    # Engine off (heat soak after a drive) is not called a running engine overheating.
    off = g.GuidedRun("charging")
    off.feed(0.0, {"control_module_voltage": 12.6, "rpm": 0, "coolant_temp_c": 108.0})
    assert off.verdict is None


def test_a_speed_that_drops_out_mid_step_is_not_called_parked_rev073():
    """Codex, 5 Dec: one zero speed at the start, then no speed through every later sample, gave ok with no note."""
    run = g.GuidedRun("fuel_trim")
    t = 0.0
    for step in g.steps("fuel_trim"):
        rpm = 750 if step.key == "idle" else 2500
        while run.step is not None and run.step.key == step.key:
            values = {"rpm": rpm, "coolant_temp_c": 90.0, "short_fuel_trim_pct": 1.0, "long_fuel_trim_pct": 1.0}
            if t == 0.0:
                values["speed_kmh"] = 0.0
            run.feed(t, values)
            t += 1.0
    v = run.verdict
    assert v is not None and v.status == "ok"
    assert v.numbers["parked"] == "not_confirmed" and v.numbers["speed_missing_steps"] == ["idle", "rpm_2500"]
    assert g.NO_SPEED[0] in v.say[0] and g.NO_SPEED[1] in v.say[1]


@pytest.mark.parametrize("rpm, status", [(1, "problem"), (400, "problem"), (401, "problem"), (None, "unclear")])
def test_a_hot_engine_ends_the_test_unless_it_reports_zero_rpm_rev074(rpm, status):
    """Codex, MSG-045: 400 rpm is no general proof the engine runs. Any rotation is running; a missing rpm is
    unknown and still stops the instructions, with the advice to stop the engine and let it cool."""
    run = g.GuidedRun("warmup")
    values = {"coolant_temp_c": 120.0, "speed_kmh": 0.0}
    if rpm is not None:
        values["rpm"] = rpm
    run.feed(0.0, values)
    assert run.verdict is not None and run.verdict.status == status and run.step is None
    assert "وقّف" in run.verdict.say[0] and "stop" in run.verdict.say[1].lower()
    if rpm is None:
        assert run.verdict.numbers["engine"] == "unknown"
    off = g.GuidedRun("warmup")
    off.feed(0.0, {"coolant_temp_c": 120.0, "speed_kmh": 0.0, "rpm": 0})
    assert off.verdict is None                                   # 0 rpm: engine off, heat soak
