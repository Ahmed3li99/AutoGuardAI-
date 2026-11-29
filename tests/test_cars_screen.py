"""T17, My cars and New car (tasks/T17-redesign-plan-AR.md): the gaps the 10 checks found."""
import numpy as np
import pandas as pd
import pytest

from ai.events import AnalysisResult
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis


def _session(n=600, basis=TimeBasis.RELATIVE_RECORDED, name="trip.csv"):
    data = pd.DataFrame({"t_s": np.arange(n, dtype=float), "rpm": 800.0, "speed_kmh": 0.0})
    return NormalizedSession(data, SessionMetadata(name, DataOrigin.RECORDED, basis))


@pytest.fixture
def cars(tmp_path, qapp):
    pytest.importorskip("PySide6")
    from app.i18n import lang, set_lang
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    previous = lang()
    set_lang("ar")
    state = AppState(Repository(connect(tmp_path / "c.sqlite3")))
    made = []

    def open_dialog():
        from app.pages.cars_dialog import CarsDialog
        d = CarsDialog(state)
        d.show()
        made.append(d)
        return d
    yield state, open_dialog
    for d in made:
        d.close()
    set_lang(previous)


def _column(d, header):
    heads = [d.table.horizontalHeaderItem(c).text() for c in range(d.table.columnCount())]
    c = heads.index(header)
    return [d.table.item(r, c).text() for r in range(d.table.rowCount())]


def test_without_a_car_no_empty_progress_bar(cars):
    _, open_dialog = cars
    d = open_dialog()
    assert not d.progress.isVisibleTo(d)                                # no "0%" for a car that does not exist
    assert d.active_lbl.text()                                          # says to add a car


def test_no_trip_is_marked_healthy_with_a_tick(cars):
    state, open_dialog = cars
    repo = state.repo
    vid = repo.save_vehicle("لانسر")
    repo.set_setting("active_vehicle_id", vid)
    sid = repo.save_session(_session())
    repo.save_analysis(sid, AnalysisResult([], {}, {"rules": {"status": "ok"}}, {}, {}))
    repo.set_session_vehicle(sid, vid)
    d = open_dialog()
    assert _column(d, "التحليل") == ["مفيش تحذيرات"]                    # a fact, not a health badge
    from PySide6.QtWidgets import QLabel
    texts = [w.text() for w in d.findChildren(QLabel)] + [d.progress.format()]
    assert not any("✓" in t for t in texts)


def test_duration_follows_the_home_screen_rules(cars):
    state, open_dialog = cars
    state.repo.save_vehicle("لانسر")                                    # the trips table needs a car
    state.repo.save_session(_session(600))
    state.repo.save_session(_session(3000, TimeBasis.SYNTHETIC_CLOCK, "excel.xlsx"))
    d = open_dialog()
    assert sorted(_column(d, "المدة")) == sorted(["10 دقائق", "غير معروفة (الملف بلا توقيت)"])


def test_each_trip_checkbox_says_which_trip_it_is_for(cars):
    state, open_dialog = cars
    vid = state.repo.save_vehicle("لانسر")
    state.repo.save_session(_session(name="morning.csv"))
    d = open_dialog()
    assert d.vid() == vid
    from PySide6.QtWidgets import QCheckBox
    names = [cb.accessibleName() for cb in d.table.findChildren(QCheckBox)]
    assert len(names) == 2 and all("morning" in n for n in names)


def test_questions_and_messages_use_the_interface_language(qapp):
    from app.i18n import lang, set_lang
    from app.widgets.common import message_box, question_box
    previous = lang()
    set_lang("ar")
    try:
        box, yes = question_box(None, "امسح العربية", "تمسح؟", "امسح")
        assert sorted(b.text() for b in box.buttons()) == sorted(["امسح", "إلغاء"])
        assert box.escapeButton() is not yes and box.defaultButton() is not yes   # Enter or Esc never delete
        info = message_box(None, "تم", "اتحفظ")                           # kept alive while its buttons are read
        assert [b.text() for b in info.buttons()] == ["تمام"]
    finally:
        set_lang(previous)


def test_delete_car_asks_first_and_keeps_the_car_on_cancel(cars, monkeypatch):
    from app.pages import cars_dialog
    state, open_dialog = cars
    vid = state.repo.save_vehicle("لانسر")
    d = open_dialog()
    monkeypatch.setattr(cars_dialog, "ask", lambda *a, **k: False)
    d.delete_car()
    assert [v["id"] for v in state.repo.list_vehicles()] == [vid]
    monkeypatch.setattr(cars_dialog, "ask", lambda *a, **k: True)
    d.delete_car()
    assert state.repo.list_vehicles() == []


def test_keyboard_order_and_escape(cars, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    state, open_dialog = cars
    state.repo.save_vehicle("لانسر")
    d = open_dialog()
    wanted = [d.cars, d.b_new, d.b_active, d.b_delete, d.powertrain, d.b_close]
    order, w = [], d.cars
    for _ in range(200):
        if w in wanted and w not in order:
            order.append(w)
        w = w.nextInFocusChain()
    assert order == wanted                                              # Tab follows the screen
    QTest.keyClick(d, Qt.Key_Escape)
    assert not d.isVisible()


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_checkboxes_show_their_box_and_a_disabled_delete_does_not_look_active(qapp, mode):
    """Found in the captures: an unchecked box drew nothing, and the red 'Delete' rule beat the disabled one."""
    from app import theme
    qss = theme.build_qss(theme.PALETTES[mode])
    indicator = qss[qss.index("QCheckBox::indicator {"):]
    assert "border:" in indicator.split("}")[0]                        # the empty box is drawn
    assert "QCheckBox::indicator:checked" in qss and "check.svg" in qss
    assert "QPushButton#danger:disabled" in qss
    primary = qss[qss.index("QPushButton#primary:disabled {"):].split("}")[0]
    assert theme.PALETTES[mode]["disabled_bg"] in primary                 # looks off, like every disabled button


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_year_field_shows_its_text_and_drawn_arrows(qapp, mode):
    """Found in the captures: the spin box arrows had no style and drew as broken boxes."""
    from app import theme
    from app.pages.cars_dialog import NewCarDialog
    qss = theme.build_qss(theme.PALETTES[mode])
    assert "QSpinBox::up-arrow" in qss and "chevron_up.svg" in qss and "QSpinBox::down-arrow" in qss
    previous = qapp.styleSheet()
    qapp.setStyleSheet(qss)
    try:
        d = NewCarDialog()
        d.show()
        qapp.processEvents()
        assert d.year.lineEdit().width() > 60                         # room for "unknown" or a year
        d.close()
    finally:
        qapp.setStyleSheet(previous)


def test_without_a_car_the_learning_and_trips_say_what_to_do_first(cars):
    _, open_dialog = cars
    d = open_dialog()
    assert d.learn_lbl.text()
    assert not d.trips_card.isVisibleTo(d)


def test_larger_text_scrolls_instead_of_squeezing_the_cards(cars, qapp):
    """Found in the large-font capture: the fixed-size window squeezed the trips table to one row and cut
    the button text."""
    import re

    from app import theme
    state, open_dialog = cars
    theme.load_fonts()                                                  # the squeeze shows with the real fonts
    vid = state.repo.save_vehicle("لانسر")
    for _ in range(3):
        state.repo.set_session_vehicle(state.repo.save_session(_session()), vid)
    previous = qapp.styleSheet()
    qapp.setStyleSheet(re.sub(r"font-size:\s*([\d.]+)pt", lambda m: f"font-size: {float(m.group(1)) * 1.4:.1f}pt",
                              theme.build_qss(theme.PALETTES["light"])))
    try:
        d = open_dialog()
        d.setFixedSize(1100, 780)                                       # the size the dialog opens at
        qapp.processEvents()
        assert d.table.height() >= 180
        for b in (d.b_new, d.b_active, d.b_delete, d.b_learn):
            assert b.height() >= b.sizeHint().height()                 # no button shorter than its text
    finally:
        qapp.setStyleSheet(previous)


# ---- REV-029: a trip with a trouble code or a lit lamp is never a normal reference --------------------
def _scanned(stored=(), pending=(), mil=False, name="trip.csv"):
    s = _session(name=name)
    s.meta.diagnostic_scan = {"status": "ok", "codes": list(stored), "pending": {"status": "ok", "codes": list(pending)},
                              "mil": mil, "scanned_at": "2026-11-29T01:00:00", "source": "simulated-obd-adapter"}
    return s


def _analysed_trip(repo, vid, session):
    sid = repo.save_session(session)
    repo.save_analysis(sid, AnalysisResult([], {}, {"rules": {"status": "ok"}}, {}, {}))   # no rule warning
    repo.set_session_vehicle(sid, vid)
    return sid


@pytest.mark.parametrize("evidence", [{"stored": ["P0300"], "mil": True},     # the reviewer's case
                                      {"stored": ["P0300"]}, {"pending": ["P0171"]}, {"mil": True}])
def test_a_trip_with_fault_evidence_cannot_become_a_reference(cars, evidence):
    state, _ = cars
    repo = state.repo
    vid = repo.save_vehicle("لانسر")
    bad = _analysed_trip(repo, vid, _scanned(**evidence))
    clean = _analysed_trip(repo, vid, _scanned())                       # control: a scan with nothing found
    with pytest.raises(ValueError, match="trouble code"):
        repo.set_reference(bad, True)
    repo.set_reference(clean, True)
    assert repo.reference_sessions(vid) == [clean]


def test_an_old_reference_with_fault_evidence_is_not_used(cars):
    state, _ = cars
    repo = state.repo
    vid = repo.save_vehicle("لانسر")
    old = _analysed_trip(repo, vid, _scanned(stored=["P0300"], mil=True))
    clean = _analysed_trip(repo, vid, _scanned())
    with repo.conn:                                                     # approved before this check existed
        repo.conn.execute("UPDATE sessions SET is_reference=1 WHERE id IN (?, ?)", (old, clean))
    assert repo.reference_sessions(vid) == [clean]


def test_the_trip_list_shows_the_fault_evidence_and_blocks_the_reference(cars):
    from PySide6.QtWidgets import QCheckBox
    state, open_dialog = cars
    repo = state.repo
    vid = repo.save_vehicle("لانسر")
    _analysed_trip(repo, vid, _scanned(stored=["P0300"], mil=True, name="bad.csv"))
    _analysed_trip(repo, vid, _scanned(name="clean.csv"))
    from ai.explain import display_name
    bad, clean = display_name("bad.csv", "ar"), display_name("clean.csv", "ar")
    d = open_dialog()
    status = dict(zip(_column(d, "الرحلة"), _column(d, "التحليل")))
    assert "P0300" in status[bad] and "اللمبة مضاءة" in status[bad]
    assert status[clean] == "مفيش تحذيرات"
    refs = {cb.accessibleName().rsplit(": ", 1)[0]: cb for cb in d.table.findChildren(QCheckBox)
            if cb.accessibleName().endswith("رحلة مرجعية سليمة")}
    assert not refs[bad].isEnabled() and refs[bad].toolTip()
    assert refs[clean].isEnabled()
