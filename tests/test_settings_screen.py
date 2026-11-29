"""T17, Settings (tasks/T17-redesign-plan-AR.md): the gaps the 10 checks found."""
import re

import pytest


@pytest.fixture
def settings(tmp_path, qapp, monkeypatch, request):
    pytest.importorskip("PySide6")
    from app import theme
    from app.i18n import lang, set_lang
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    monkeypatch.setenv("AUTOGUARD_HOME", str(tmp_path / ("a_long_home_folder_name_" * 4)))
    previous_lang, previous_css = lang(), qapp.styleSheet()
    set_lang(getattr(request, "param", "ar"))
    theme.load_fonts()
    qapp.setStyleSheet(theme.build_qss(theme.PALETTES["light"]))
    state = AppState(Repository(connect(tmp_path / "s.sqlite3")))
    made = []

    def open_page(css=None):
        from PySide6.QtWidgets import QDialog, QVBoxLayout

        from app.pages.settings_page import SettingsPage
        if css:
            qapp.setStyleSheet(css)
        page = SettingsPage(state)
        d = QDialog()
        QVBoxLayout(d).addWidget(page)
        d.resize(820, 760)                                              # as main_window opens it
        d.show()
        qapp.processEvents()
        made.append(d)
        return page
    yield state, open_page
    for d in made:
        d.close()
    qapp.setStyleSheet(previous_css)
    set_lang(previous_lang)


def _scroll(page):
    from PySide6.QtWidgets import QScrollArea
    return page.findChild(QScrollArea)


@pytest.mark.parametrize("settings", ["ar", "en"], indirect=True)
def test_the_page_fits_the_dialog_without_sideways_scrolling(settings):
    _, open_page = settings
    page = open_page()
    assert _scroll(page).horizontalScrollBar().maximum() == 0          # nothing cut on either side


def test_larger_text_still_fits_the_width(settings):
    from app import theme
    _, open_page = settings
    big = re.sub(r"font-size:\s*([\d.]+)pt", lambda m: f"font-size: {float(m.group(1)) * 1.4:.1f}pt",
                 theme.build_qss(theme.PALETTES["light"]))
    page = open_page(big)
    assert _scroll(page).horizontalScrollBar().maximum() == 0


def test_the_database_path_is_shown_whole_in_a_copyable_field(settings):
    from database.connection import default_db_path
    _, open_page = settings
    page = open_page()
    assert page.db_path.isReadOnly() and page.db_path.text() == str(default_db_path())


def test_limits_that_contradict_each_other_are_not_saved(settings):
    from app.i18n import tr
    state, open_page = settings
    page = open_page()
    page.rule_w["coolant_warning_c"].setValue(100.0)                   # below the observation limit (105)
    page.save_rules()
    assert state.repo.get_setting("rule_config") is None                # nothing saved
    assert page.rules_status.text().startswith(tr("not_saved_prefix"))
    page.rule_w["coolant_warning_c"].setValue(112.0)
    page.save_rules()
    assert state.repo.get_setting("rule_config")["coolant_warning_c"] == 112.0
    assert page.rules_status.text() and not page.rules_status.text().startswith(tr("not_saved_prefix"))


def test_saving_the_profile_answers_in_the_page(settings):
    state, open_page = settings
    page = open_page()
    page.v_name.setText("لانسر")
    page.save_profile()
    assert page.profile_status.text()
    assert [v["name"] for v in state.repo.list_vehicles()] == ["لانسر"]


def test_the_profile_shown_is_the_one_that_gets_saved(settings):
    """Found while testing: the form showed the car of the open trip but saved over the current car."""
    import numpy as np
    import pandas as pd

    from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
    state, open_page = settings
    repo = state.repo
    trip_car, current_car = repo.save_vehicle("trip car"), repo.save_vehicle("current car")
    repo.set_setting("active_vehicle_id", current_car)
    data = pd.DataFrame({"t_s": np.arange(60.0), "rpm": 800.0})
    session = NormalizedSession(data, SessionMetadata("t.csv", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))
    sid = repo.save_session(session, None, trip_car)
    state.set_session(session, None, sid)                               # a trip of the other car is open
    page = open_page()
    assert page.v_name.text() == "current car"                          # the car the Save button writes to
    page.v_notes.setText("checked")
    page.save_profile()
    names = {v["id"]: (v["name"], v["notes"]) for v in repo.list_vehicles()}
    assert names[trip_car] == ("trip car", "")                            # the other car is untouched
    assert names[current_car] == ("current car", "checked")


def test_the_adapter_note_names_the_home_button(settings):
    from PySide6.QtWidgets import QLabel
    _, open_page = settings
    page = open_page()
    text = " ".join(w.text() for w in page.findChildren(QLabel))
    assert "«فتح الاتصال»" in text and "اتصل بالعربية" not in text


def test_labels_inside_groups_have_no_grey_box(qapp):
    from app import theme
    for mode in ("light", "dark"):
        assert "QGroupBox QLabel" in theme.build_qss(theme.PALETTES[mode])


# ---- REV-030: time limits must run on the one-second grid ---------------------------------------------
def _rpm_trip(n=60):
    import numpy as np
    import pandas as pd
    t = np.arange(float(n))
    return pd.DataFrame({"t_s": t, "rpm": 900.0 + t, "speed_kmh": t})


@pytest.mark.parametrize("value", [0.0, 0.5])
def test_the_page_cannot_set_a_window_the_analysis_cannot_run(settings, value):
    _, open_page = settings
    page = open_page()
    box = page.rule_w["stuck_window_s"]
    box.setValue(value)
    assert box.value() >= 2 and float(box.value()).is_integer()        # whole seconds, at least two samples


@pytest.mark.parametrize(("saved", "used"), [(0.0, 30.0), (0.5, 30.0), (2.0, 2.0)])
def test_a_saved_window_is_used_only_if_the_analysis_can_run_it(settings, saved, used):
    from ai.rules_baseline import run_rules
    from app.state import AppState
    state, open_page = settings
    state.repo.set_setting("rule_config", {"stuck_window_s": saved, "rpm_min_duration_s": 0.5})
    reopened = AppState(state.repo)                                     # the app opened again
    cfg = reopened.rule_config()
    assert cfg.stuck_window_s == used                                   # a bad saved value falls back to the default
    assert cfg.rpm_min_duration_s == 3.0
    run_rules(_rpm_trip(), cfg)                                         # no ValueError
    page = open_page()
    assert page.rule_w["stuck_window_s"].value() == used
