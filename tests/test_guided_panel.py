"""The guided parked-car tests on the live connection screen (app/pages/guided_panel.py): each step waits for
«جاهز، ابدأ», samples before it never count, the verdict is said with a status word in both languages, and a
dropped connection ends the test as "unclear", never a pass or a fault."""
from types import SimpleNamespace

import pytest

from core import guided_tests as g


@pytest.fixture
def panel(qapp):
    pytest.importorskip("PySide6")
    from app.i18n import lang, set_lang
    previous = lang()

    def make(language: str):
        from app.pages.guided_panel import GuidedPanel
        set_lang(language)
        p = GuidedPanel()
        p.show()
        made.append(p)
        return p

    made = []
    yield make
    for p in made:
        p.close()
    set_lang(previous)


def _walk(p, step_values, t=0.0):
    """Press «جاهز، ابدأ» for every step and feed it one reading a second until the step moves on."""
    for values in step_values:
        assert p.waiting and p.b_go.isEnabled()
        p.b_go.click()
        assert not p.waiting and not p.b_go.isEnabled()
        index = p.run.index
        while p.run is not None and p.run.index == index:
            p.feed(t, values)
            t += 1.0
    return t


CHARGING_OK = ({"control_module_voltage": 12.6}, {"rpm": 750, "control_module_voltage": 14.2},
               {"rpm": 760, "control_module_voltage": 13.9})
NOT_CHARGING = ({"control_module_voltage": 12.5}, {"rpm": 750, "control_module_voltage": 12.55},
                {"rpm": 760, "control_module_voltage": 12.5})


def test_a_step_waits_for_ready_and_readings_before_it_do_not_count(panel):
    p = panel("en")
    p.start("charging")
    assert not p.run_box.isHidden() and p.result_box.isHidden() and not p.pick_box.isEnabled()
    assert p.step_lbl.text() == g.steps("charging")[0].say[1]
    assert "Ready, start" in p.progress_lbl.text()
    for i in range(40):                                   # the owner is still turning the key: nothing counts
        p.feed(float(i), {"rpm": 800, "control_module_voltage": 14.1})
    assert p.run.index == 0 and p.run.remaining_s(40.0) == g.steps("charging")[0].seconds
    assert "Engine RPM" in p.values_lbl.text() or "ECU voltage" in p.values_lbl.text()


def test_charging_ok_shows_the_verdict_with_its_word_and_sources_in_english(panel):
    p = panel("en")
    p.start("charging")
    _walk(p, CHARGING_OK)
    assert p.run is None and p.run_box.isHidden() and not p.result_box.isHidden() and p.pick_box.isEnabled()
    assert p.status.text() == "OK"
    assert p.result_title.text() == g.title("charging")[1]
    assert p.say_lbl.text() == p.results["charging"].say[1]
    assert p.sources_lbl.text().startswith("Sources: ") and "https://" in p.sources_lbl.text()
    assert p.note_lbl.text() == g.GENERIC_NOTE[1]


def test_not_charging_says_problem_and_what_to_tell_the_mechanic_in_arabic(panel):
    p = panel("ar")
    p.start("charging")
    _walk(p, NOT_CHARGING)
    v = p.results["charging"]
    assert v.status == "problem"
    assert p.status.text() == "فيه مشكلة"                  # the status is a word, not a colour alone
    assert p.say_lbl.text() == v.say[0] and "مش بيشحن" in p.say_lbl.text()
    assert p.tell_lbl.text().startswith("قول للميكانيكي: ") and v.tell_mechanic[0] in p.tell_lbl.text()
    assert "12.5" in p.say_lbl.text()                     # the numbers it judged by are in the sentence itself


def test_a_dropped_connection_ends_the_test_as_unclear_never_a_result(panel):
    for language, word, phrase in (("en", "Unclear", "connection"), ("ar", "مش واضح", "الاتصال")):
        p = panel(language)
        p.start("charging")
        _walk(p, CHARGING_OK[:1])                          # the resting step is done, the idle one is waiting
        p.connection_lost()
        assert p.run is None and p.run_box.isHidden() and not p.result_box.isHidden()
        assert p.status.text() == word and phrase in p.say_lbl.text()
        assert p.tell_lbl.text() == "" and p.sources_lbl.text() == ""
        assert "charging" not in p.results                # nothing half-done reaches the mechanic


def test_cancel_returns_to_the_test_list_and_a_lost_link_without_a_test_does_nothing(panel):
    p = panel("en")
    p.connection_lost()
    assert p.result_box.isHidden()
    p.start("fuel_trim")
    p.cancel()
    assert p.run is None and p.run_box.isHidden() and p.result_box.isHidden() and p.pick_box.isEnabled()


def test_verdict_lines_give_the_mechanic_each_finished_test(panel):
    from app.pages.guided_panel import verdict_lines
    p = panel("en")
    p.start("charging")
    _walk(p, NOT_CHARGING)
    lines = verdict_lines(p.results)
    assert len(lines) == 1 and g.title("charging")[1] in lines[0]
    assert "Problem found" in lines[0] and p.results["charging"].say[1] in lines[0]


def test_the_live_screen_shows_the_tests_only_while_the_car_answers(qapp, tmp_path):
    pytest.importorskip("PySide6")
    from app.i18n import lang, set_lang
    from app.pages.live_dialog import LiveDialog
    from app.state import AppState
    from core.data_sources.base import Reading
    from core.schema import DataOrigin
    from database.connection import connect
    from database.repositories import Repository
    previous = lang()
    set_lang("en")
    dialog = LiveDialog(AppState(Repository(connect(tmp_path / "live.sqlite3"))))
    try:
        dialog.source = SimpleNamespace(recorded=[], simulated=True)
        dialog.show()
        qapp.processEvents()
        assert dialog.guided.isHidden()
        dialog._connected({"port": "COM3", "protocol": "ISO 15765-4", "vin": None,
                           "signals": ["rpm", "control_module_voltage"],
                           "diagnostic_scan": {"status": "ok", "codes": [], "pending": {"status": "ok", "codes": []},
                                               "mil": False}})
        assert not dialog.guided.isHidden()
        dialog.guided.start("charging")
        dialog.guided.b_go.click()
        dialog._reading(Reading(0.0, {"control_module_voltage": 12.6}, DataOrigin.SYNTHETIC))
        assert dialog.guided.run.samples["rest"]            # the live reading reached the running step
        dialog._stopped()
        assert dialog.guided.run is None and dialog.guided.status.text() == "Unclear"
    finally:
        dialog._save_after_stop = False
        dialog.recording = False
        dialog.close()
        set_lang(previous)


class _Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _simulated(car_fault: str):
    """The real OBD reading code over the simulated adapter with a simulated parked car, on a fake clock."""
    from core.data_sources.obd_optional import OBDDataSource
    from core.data_sources.obd_simulator import ParkedCar, simulated_obd_module
    clock = _Clock()
    car = ParkedCar(car_fault, clock=clock)
    source = OBDDataSource(None, enabled=True, obd_module=simulated_obd_module(clock=clock, parked=car),
                           simulated=True, clock=clock)
    source.open()
    return source, car, clock


@pytest.mark.parametrize("test, fault, status, words", [
    ("charging", "none", "ok", "the alternator charges"),
    ("charging", "not_charging", "problem", "not charging"),
    ("fuel_trim", "none", "ok", "normal"),
    ("fuel_trim", "vacuum_leak", "problem", "vacuum leak"),
    ("fuel_trim", "weak_fuel", "problem", "pump"),
    ("warmup", "none", "ok", "normal warm-up"),
])
def test_the_simulated_parked_car_shows_each_demo_fault_through_the_real_reading_code(panel, test, fault, status,
                                                                                     words):
    p = panel("en")
    source, car, clock = _simulated("none")
    try:
        p.set_demo(car)
        assert not p.demo_box.isHidden()
        p.demo_fault.setCurrentIndex(p.demo_fault.findData(fault))
        assert car.fault == fault
        p.start(test)
        assert not p.demo_box.isEnabled() and car.step == "rest"
        for _ in range(3):                                       # waiting: the simulated car stands parked
            clock.t += 1.0
            r = source.poll_once()
            p.feed(r.t_s, r.values)
            assert r.values["rpm"] == 0.0
        while p.run is not None:
            if p.waiting:
                p.b_go.click()
                assert car.step == p.run.step.key
            clock.t += 1.0
            r = source.poll_once()
            p.feed(r.t_s, r.values)
            assert clock.t < 1000.0 + 1200, "the test never ended"
        v = p.results[test]
        assert v.status == status, v
        assert words.lower() in v.say[1].lower(), v.say[1]
        assert car.step is None and p.demo_box.isEnabled()        # back to the recorded trip after the test
        assert source.read_session().meta.origin.value == "synthetic"   # never presented as a real car
    finally:
        source.close()


def test_a_real_car_shows_no_demo_fault_choice(panel):
    p = panel("ar")
    p.set_demo(None)
    assert p.demo_box.isHidden()
    p.start("charging")
    p.begin_step()                                               # no simulated car to move: nothing breaks
    assert p.run.step.key == "rest" and not p.waiting


def test_moving_or_overheating_while_waiting_ends_the_test_on_screen_rev073_rev074(panel):
    p = panel("ar")
    p.start("fuel_trim")
    p.feed(0.0, {"rpm": 800, "speed_kmh": 30.0})                  # still waiting for «جاهز، ابدأ»
    assert p.run is None and not p.result_box.isHidden() and p.status.text() == "مش واضح"
    assert "اتحركت" in p.say_lbl.text()
    p.start("warmup")
    p.feed(1.0, {"rpm": 800, "coolant_temp_c": 118.0, "speed_kmh": 0.0})
    assert p.run is None and p.status.text() == "فيه مشكلة" and "وقّف الموتور" in p.say_lbl.text()
