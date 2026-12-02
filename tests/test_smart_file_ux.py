"""Tests for Smart File UX: default folders, remembered directories, persisted tool paths, and quick-file menus."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from app.pages import home_page, import_page, personal_coding, report_page
from app.personal import bench
from app.state import AppState
from core.data_sources.files import RecordedFileSource
from core.paths import (
    SAMPLE_DIR,
    default_save_path,
    discover_quick_files,
    remember_dir,
    remembered_dir,
    smart_open_dir,
    user_exports_dir,
)
from database.connection import connect
from database.repositories import Repository


def test_smart_paths_default_outside_repo_and_remember(tmp_path):
    exports = user_exports_dir()
    assert exports.is_dir()
    save_target = default_save_path("ecu_inventory.json", "inventory")
    assert save_target.parent == exports
    assert save_target.name == "ecu_inventory.json"

    rec_dir = smart_open_dir("recording")
    assert rec_dir == (SAMPLE_DIR if SAMPLE_DIR.is_dir() else exports)

    custom_dir = tmp_path / "my_logs"
    custom_dir.mkdir()
    sample_csv = custom_dir / "trip.csv"
    sample_csv.write_text("time_s,rpm\n0,800\n", encoding="utf-8")
    remember_dir("recording", sample_csv)
    assert remembered_dir("recording") == custom_dir
    assert smart_open_dir("recording") == custom_dir

    exe_dir = smart_open_dir("companion_exe")
    assert exe_dir.is_dir() and str(exe_dir) != ""

    inv_file = exports / "saved_inv.json"
    inv_file.write_text('{"schema_version":"module-inventory-v1","modules":[]}', encoding="utf-8")
    found = discover_quick_files()
    assert any(p.name == "saved_inv.json" for p in found["user_files"])
    assert any(p.suffix == ".csv" for p in found["samples"])


def test_coding_page_persists_companion_exe_and_quick_menu(qapp, qtbot, monkeypatch, tmp_path):
    repo = Repository(connect(tmp_path / "app.sqlite3"))
    state = AppState(repo)
    page = personal_coding.CodingPage(state)
    qtbot.addWidget(page)

    fake_exe = tmp_path / "FORScan.exe"
    fake_exe.write_bytes(b"MZ")
    captured_dirs: list[str] = []

    def fake_open(_parent, _caption, start_dir, _filt=""):
        captured_dirs.append(start_dir)
        return str(fake_exe), "EXE"

    monkeypatch.setattr(QFileDialog, "getOpenFileName", fake_open)
    page._browse_companion_exe()
    assert captured_dirs and captured_dirs[0] != ""
    assert json.loads(repo.get_setting("companion_tool_paths"))["forscan"] == str(fake_exe)

    # New instance automatically restores persisted custom tool path
    page2 = personal_coding.CodingPage(AppState(repo))
    qtbot.addWidget(page2)
    assert page2._custom_tool_paths["forscan"] == str(fake_exe)

    # Quick-files menu includes bundled CSV samples and runs inspect cleanly
    menu = page._build_quick_files_menu()
    csv_actions = [a for a in menu.actions() if a.text().endswith(".csv")]
    assert csv_actions
    csv_actions[0].trigger()
    assert page.result.toPlainText().strip() != ""


def test_all_dialogs_pass_nonempty_smart_start_directory(qapp, qtbot, monkeypatch, tmp_path):
    seen_open_dirs: list[str] = []
    seen_save_dirs: list[str] = []

    def cancel_open(_parent, _caption, start_dir="", _filt="", *_rest):
        seen_open_dirs.append(start_dir)
        return "", ""

    def cancel_save(_parent, _caption, start_dir="", _filt="", *_rest):
        seen_save_dirs.append(start_dir)
        return "", ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", cancel_open)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", cancel_save)

    repo = Repository(connect(tmp_path / "dialogs.sqlite3"))
    state = AppState(repo)
    session = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_idle3.csv").read_session()
    state.set_session(session, None, None)

    home = home_page.HomePage(state, lambda: None, lambda: None)
    imp = import_page.ImportPage(state)
    rep = report_page.ReportPage(state)
    coding = personal_coding.CodingPage(state)
    b = bench.BenchWidget()
    for w in (home, imp, rep, coding, b):
        qtbot.addWidget(w)

    home.open_file()
    imp.open_file()
    coding.open_recording()
    coding.open_inventory()
    coding.open_abt()
    coding._pick_and_compare_abt()
    coding.uds_widget._open_import_pack()
    coding.uds_widget._open_import_unlockecu()

    assert len(seen_open_dirs) == 8
    assert all(d and Path(d).is_dir() for d in seen_open_dirs)

    rep._ask("session.csv", "CSV (*.csv)")
    b._export_log_dialog()
    coding.uds_widget._export_pack_template()
    coding.uds_widget.scan_ecus()
    coding.uds_widget.export_inventory()

    assert len(seen_save_dirs) == 4
    exports_str = str(user_exports_dir())
    assert all(Path(d).parent == Path(exports_str) for d in seen_save_dirs)
