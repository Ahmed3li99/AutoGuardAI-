import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

SAMPLE = ROOT / "data" / "sample"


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
    still used by their charts, and deleting them or their windows aborted the process."""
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
