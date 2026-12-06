import gc
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["AUTOGUARD_NO_WARMUP"] = "1"     # the mechanic page must not load the real models in a test

SAMPLE = ROOT / "data" / "sample"

gc.disable()    # the collector freeing Qt objects crashed the suite (see qt_windows_outlive_the_test)


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOGUARD_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


_KEPT_WINDOWS: list = []


@pytest.fixture(autouse=True)
def qt_windows_outlive_the_test():
    """REV-013: keep every parentless window a test leaves behind until the process ends.

    Left to Python's garbage collector, such a page (tied to its AppState in a reference cycle through
    signal connections) was destroyed at an arbitrary later moment, and the process crashed after the
    pytest summary (0xC0000005, no Python frame). Measured: on a minimal HomePage test 2 of 3 runs crashed
    when the page was collected and 0 of 4 when it was kept; tests/test_home_screen.py crashed 4 of 4.
    Deleting the windows through Qt instead was tried and rejected: pyqtgraph menus are parentless but
    still used by their charts, and deleting them or their windows aborted the process.

    6 Dec 2026: keeping the windows was not enough. The full suite crashed the same way (0xC0000005 inside
    pytest-qt's processEvents) at test_rev042_ui_separates_dtc_failure_from_zero, at HEAD 3992f30 as well;
    the 206 tests before it passed with automatic garbage collection off and crashed with it on, and no
    smaller group of files was enough. Freezing what earlier tests left (gc.freeze) moved the crash to
    test_inventory_export_roundtrip_is_labeled_and_private (the coding test files run together), which
    passed with collection off: the collector also frees Qt objects the running test made. So automatic
    collection is off for the whole test process (gc.disable at the top of this file); reference counting
    still frees everything that is not in a cycle. Whether the app itself can hit this is not known: its
    pages live as long as the window."""
    yield
    if "PySide6.QtWidgets" not in sys.modules:          # a test that never touched Qt
        return
    from PySide6.QtCore import QThreadPool
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return
    QThreadPool.globalInstance().waitForDone(30000)     # background work started by the test ends here
    app.processEvents()
    _KEPT_WINDOWS.extend(w for w in QApplication.topLevelWidgets() if w.parent() is None)


@pytest.fixture
def toyota_sample() -> Path:
    return SAMPLE / "toyota_carobd_ufpe7.csv"


@pytest.fixture
def diesel_sample() -> Path:
    return SAMPLE / "dieselobd_test_excerpt_3000rows.xlsx"
