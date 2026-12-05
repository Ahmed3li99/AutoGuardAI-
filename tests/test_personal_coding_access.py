import os
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from app.i18n import lang, set_lang
from app.main_window import MainWindow
from app.pages import personal_coding as coding
from app.personal import workbench
from app.state import AppState
from database.connection import connect
from database.repositories import Repository


@pytest.fixture(params=["ar", "en"])
def window(request, qapp, tmp_path, qtbot):
    previous = lang()
    state = AppState(Repository(connect(tmp_path / "app.db")))
    state.lang = request.param
    window = MainWindow(state)
    qtbot.addWidget(window)
    window.show()
    yield window
    window.close()
    set_lang(previous)


def test_normal_app_separately_locks_each_open(window, isolated_home, monkeypatch):
    attempts = []
    real_pin = os.environ.get("AUTOGUARD_TEST_UNLOCK")
    if real_pin:
        assert coding.password_matches(real_pin)
    else:
        original = coding.password_matches
        monkeypatch.setattr(coding, "password_matches", lambda value: value == "temporary-test-input" or original(value))
    pin = real_pin or "temporary-test-input"
    database = Path(isolated_home) / workbench.DB_NAME

    def cancel_after_wrong():
        gate = QApplication.activeModalWidget()
        attempts.append(("gate", isinstance(gate, coding.AccessDialog), gate.password.echoMode()))
        gate.password.setText("11111111")
        QTest.keyClick(gate.password, Qt.Key_Return)
        attempts.append(("denied", gate.isVisible(), bool(gate.feedback.text()), gate.password.text(), database.exists()))
        gate.reject()

    QTimer.singleShot(0, cancel_after_wrong)
    window.coding_button.click()
    assert attempts == [("gate", True, QLineEdit.Password), ("denied", True, True, "", False)]

    def inspect_workspace():
        dialog = QApplication.activeModalWidget()
        page = dialog.findChild(coding.CodingPage)
        attempts.append(("opened", isinstance(page, coding.CodingPage), page.tabs.count()))
        dialog.reject()

    def unlock():
        gate = QApplication.activeModalWidget()
        gate.password.setText(pin)
        QTimer.singleShot(0, inspect_workspace)
        QTest.keyClick(gate.password, Qt.Key_Return)

    QTimer.singleShot(0, unlock)
    window.coding_button.click()
    assert attempts[-1] == ("opened", True, 3)
    assert database.is_file()

    def check_relocked():
        gate = QApplication.activeModalWidget()
        attempts.append(("relocked", isinstance(gate, coding.AccessDialog), gate.password.text()))
        QTest.keyClick(gate, Qt.Key_Escape)

    QTimer.singleShot(0, check_relocked)
    window.coding_button.click()
    assert attempts[-1] == ("relocked", True, "")
    assert window.current() == "home"


def test_packaging_lock_check_refuses_wrong_values_and_keeps_none_of_them(window, isolated_home, tmp_path):
    """The check the packaged EXE runs (AUTOGUARD_SMOKE_CODING_LOCK): four wrong values refused and cleared, the
    section stays closed, the report holds kinds only, and no typed value lands in the user's folder."""
    import json

    from app.main import coding_lock_fingerprint, gui_coding_lock_check
    out = tmp_path / "lock.json"
    report = gui_coding_lock_check(window, str(out), QApplication.instance(), quit_after=False)
    assert report["outcome"] == "ok", report
    assert [a["kind"] for a in report["attempts"]] == ["eight digits", "letters", "seven digits", "empty"]
    assert report["coding_page_opened"] is False
    assert report["lock_fingerprint"] == coding_lock_fingerprint() and len(report["lock_fingerprint"]) == 64
    text = out.read_text(encoding="utf-8")
    assert "73519624" not in text and "abcdefgh" not in text
    assert json.loads(text) == report
    for f in (isolated_home.rglob("*") if isolated_home.exists() else []):
        if f.is_file():
            data = f.read_bytes()
            assert b"73519624" not in data and "73519624".encode("utf-16-le") not in data, f


def test_exact_scope_and_invalidation(window, qtbot):
    page = coding.CodingPage(window.state)
    qtbot.addWidget(page)
    for key, value in dict(make="Ford", model="F-150", year="2024", market="US").items():
        page.fields[key].setText(value)
    page.search.click()
    assert "fordservicecontent.com" in page.result.toHtml()
    page.fields["market"].setText("Kuwait")
    assert not page.result.toPlainText()
    page.search.click()
    assert "fordservicecontent.com" not in page.result.toHtml()
    page.fields["year"].setText("bad")
    page.search.click()
    assert page.result.toPlainText()


def test_simulated_change_restore_after_reopen(window, qtbot):
    page = coding.CodingPage(window.state)
    qtbot.addWidget(page)
    bench = page.tabs.widget(1)
    assert not bench.apply_button.isEnabled()
    bench.preview_button.click()
    bench.value.setCurrentIndex(1)
    assert not bench.apply_button.isEnabled()
    bench.value.setCurrentIndex(0)
    bench.preview_button.click()
    bench.apply_button.click()
    assert bench.readback()["value"] == "on"
    page.close()
    reopened = coding.CodingPage(window.state)
    qtbot.addWidget(reopened)
    other = reopened.tabs.widget(1)
    assert other.restore_button.isEnabled()
    other.restore_button.click()
    assert other.readback()["value"] == "off"

    exported = window.state.repo.conn.execute("SELECT 1").fetchone()  # db ok
    assert exported is not None
    log_file = Path(window.state.repo.conn.execute("PRAGMA database_list").fetchone()[2]).with_name("bench_log.json")
    out = other.export_log(log_file)
    import json
    payload = json.loads(out.read_text(encoding="utf-8"))
    feat = payload["features"]["welcome_light"]
    assert (feat["before"], feat["after"]) == ("off", "off")
    assert feat["readback_ok"] is True and feat["behavior_verified"] is False


def test_multi_market_manuals_inventory_and_bugfixes(window, qtbot, tmp_path):
    import hashlib
    import json

    from app.personal.catalog import DEMO, DEMO_REFERENCE, discover, read_recording

    page = coding.CodingPage(window.state)
    qtbot.addWidget(page)
    for make, model, year, market, expected_host in [
        ("Kia", "Sportage", "2021", "Kuwait", "ownersmanual.kia.com"),
        ("Hyundai", "TUCSON", "2023", "UK", "ownersmanual.hyundai.com"),
        ("Toyota", "Corolla Hybrid", "2024", "UK", "customerportal.tweddle-aws.eu"),
    ]:
        for k, v in dict(make=make, model=model, year=year, market=market).items():
            page.fields[k].setText(v)
        page.search.click()
        assert expected_host in page.result.toHtml()
        page.fields["market"].setText("US")
        page.search.click()
        assert expected_host not in page.result.toHtml()

    # Whitespace-padded identity matches when missing_identity is empty
    padded = discover({**DEMO, "make": " Demo "}, [DEMO_REFERENCE])
    assert padded["missing_identity"] == [] and padded["status"] == "documented"

    # Literal NaN/null CSV strings are not treated as populated readings
    csvp = tmp_path / "nan_trip.csv"
    raw = b"t_s,rpm,speed_kmh\n0,NaN,null\n"
    csvp.write_bytes(raw)
    csvp.with_suffix(".json").write_text(json.dumps({
        "recorded_by": "tools/obd_mcp", "origin": "synthetic",
        "recording": {"csv_sha256": hashlib.sha256(raw).hexdigest()},
    }), encoding="utf-8")
    assert read_recording(csvp)["nonempty_signal_columns"] == []

    # No-op preview is rejected so prior restore stays intact
    bench = page.tabs.widget(1)
    bench.preview_button.click()
    bench.apply_button.click()
    assert bench.value.currentData() == "on"
    assert bench.preview() is None  # 'on' -> 'on' rejected cleanly
    assert bench.restore_button.isEnabled()

    # Offline module inventory validation
    good_inv = tmp_path / "inv.json"
    good_inv.write_text(json.dumps({
        "read_only": True,
        "modules": [{"module_id": "IBU", "name": "Integrated Body Unit", "address": "0x7A0", "status": "ok"}],
    }), encoding="utf-8")
    assert page.inspect_inventory_file(good_inv) is True
    assert "IBU" in page.result.toPlainText()

    bad_inv = tmp_path / "bad_inv.json"
    bad_inv.write_text(json.dumps({
        "read_only": True,
        "modules": [{"module_id": "IBU", "name": "IBU", "write_command": "2E F1 90"}],
    }), encoding="utf-8")
    assert page.inspect_inventory_file(bad_inv) is False

    # Quick-pick vehicle populates identity and renders options immediately
    kia_idx = page.quick_pick.findText("Kia Sportage 2021 (Kuwait)")
    assert kia_idx >= 1
    page.quick_pick.setCurrentIndex(kia_idx)
    assert page.fields["make"].text() == "Kia"
    assert "ownersmanual.kia.com" in page.result.toHtml()

    # Ford As-Built (.abt) inspector verifies checksums cleanly
    abt = tmp_path / "sample.abt"
    abt.write_text("; Sample As-Built\n[APIM]\n7D0-01-01 2A2A 0502 2054\n", encoding="utf-8")
    assert page.inspect_abt_file(abt) is True
    assert "all_checksums_ok=True" in page.result.toPlainText() or "True" in page.result.toPlainText()
