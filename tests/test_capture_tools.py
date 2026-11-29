"""REV-020: the screen-capture tools report a capture only when the image was written and reads back."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from capture_dialogs import run_shots, save_capture


class _Dialog:
    def __init__(self, qapp):
        from PySide6.QtWidgets import QLabel
        self.w = QLabel("capture me")

    def show(self):
        self.w.show()

    def close(self):
        self.w.close()

    def grab(self):
        return self.w.grab()


def test_save_capture_is_true_only_for_a_readable_image(tmp_path, qapp):
    pytest.importorskip("PySide6")
    d = _Dialog(qapp)
    assert save_capture(d, tmp_path / "ok.png") is True
    (tmp_path / "blocked.png").mkdir()                    # the reviewer's case: a folder where the image goes
    assert save_capture(d, tmp_path / "blocked.png") is False


def test_one_failed_shot_is_named_and_the_others_still_run(tmp_path, qapp):
    pytest.importorskip("PySide6")
    (tmp_path / "settings.png").mkdir()

    def broken():
        raise RuntimeError("dialog could not be built")

    shots = [("settings", lambda: _Dialog(qapp)), ("tech_details", broken), ("my_cars", lambda: _Dialog(qapp))]
    assert run_shots(shots, tmp_path) == ["settings", "tech_details"]
    assert (tmp_path / "my_cars.png").is_file()
