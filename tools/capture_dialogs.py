"""T15 evidence: capture every dialog the GUI walkthrough does not reach, with a sample trip open.

Usage: python tools/capture_dialogs.py <repo> <out_dir> <ar|en> [system|light|dark]   (QT_QPA_PLATFORM=offscreen for no window)
Exit code 0 only when every image was written and reads back as a picture; otherwise the failed names are
printed and the exit code is 1 (REV-020).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def save_capture(widget, path: Path) -> bool:
    """Grab ``widget`` into ``path``; True only if the file was written and reads back as a non-empty image."""
    from PySide6.QtGui import QImage
    if not widget.grab().save(str(path)):
        return False
    return path.is_file() and not QImage(str(path)).isNull()


def run_shots(shots, out: Path, pump=lambda ms: None) -> list[str]:
    """Open, capture and close each (name, factory). Every shot is attempted; returns the names that failed."""
    failed = []
    for name, make in shots:
        try:
            d = make()
            d.show()
            pump(600)
            ok = save_capture(d, out / f"{name}.png")
            d.close()
            pump(200)
        except Exception as e:  # noqa: BLE001 - one failing dialog must not stop the others
            print("FAILED", name, type(e).__name__, e)
            failed.append(name)
            continue
        print("ok" if ok else "FAILED (image not saved)", name)
        if not ok:
            failed.append(name)
    return failed


def main() -> int:
    repo, out, lang = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    sys.path.insert(0, str(repo))
    os.chdir(repo)
    (out / "home").mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("AUTOGUARD_HOME", str(out / "home"))

    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication

    app = QApplication([])  # noqa: F841 - must exist before any widget
    from app.theme import QSS, configure_pyqtgraph, load_fonts
    load_fonts()
    QApplication.instance().setStyleSheet(QSS)
    configure_pyqtgraph()
    from app.i18n import set_lang
    from app.main_window import MainWindow
    from app.pages.ai_page import AIPage
    from app.pages.cars_dialog import CarsDialog, NewCarDialog
    from app.pages.import_page import ImportPage
    from app.pages.live_dialog import LiveDialog
    from app.pages.settings_page import SettingsPage
    from app.state import AppState
    from core.data_sources.files import RecordedFileSource
    from core.paths import SAMPLE_DIR
    from database.connection import connect
    from database.repositories import Repository

    def pump(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    state = AppState(Repository(connect(out / "home" / "db.sqlite3")))
    if len(sys.argv) > 4:                       # colour mode for the captures (T16)
        state.appearance = sys.argv[4]
    state.lang = lang
    set_lang(lang)
    win = MainWindow(state)
    win.resize(1400, 900)
    win.show()
    state.load_source_async(RecordedFileSource(SAMPLE_DIR / "toyota_carobd_ufpe7.csv"))
    for _ in range(60):
        pump(250)
        if state.session is not None:
            break
    state.run_analysis_async()
    for _ in range(120):
        pump(250)
        if state.result is not None:
            break
    pump(500)

    shots = [("settings", lambda: win._dialog("settings", SettingsPage(state), 820, 760)),
             ("tech_details", lambda: win._dialog("tech", AIPage(state))),
             ("advanced_import", lambda: win._dialog("import", ImportPage(state), 1200, 820)),
             ("my_cars", lambda: CarsDialog(state, win)),
             ("new_car", lambda: NewCarDialog(win)),
             ("live_connection", lambda: LiveDialog(state, win))]
    failed = run_shots(shots, out, pump)
    win.close()
    if failed:
        print("NOT SAVED:", ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
