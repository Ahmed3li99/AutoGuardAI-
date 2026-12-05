"""Bilingual PySide6 UI for the offline personal-coding simulator."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import icons, theme
from app.i18n import pick
from app.widgets.common import Card, Pill, h2, hline, muted, wrap
from core.paths import default_save_path, remember_dir, remembered_dir, user_data_dir, user_exports_dir

from . import session_log, workbench


def _value_words(value: str) -> str:
    """T17: the stored value ("on"/"off") said in the interface language."""
    return {"on": pick("تشغيل", "On"), "off": pick("إيقاف", "Off")}.get(value, value)


class BenchWidget(QWidget):
    """Preview, apply, read back and restore the documented demo feature.

    ``db_path`` is optional to keep the widget easy to exercise in tests; the
    normal UI always uses the per-user path returned by :func:`user_data_dir`.
    """

    def __init__(self, parent: QWidget | None = None, db_path: str | Path | None = None):
        super().__init__(parent)
        self.db_path = Path(db_path) if db_path else user_data_dir() / workbench.DB_NAME
        self.log_path = self.db_path.with_name(f"{self.db_path.stem}_log.db")
        self.db = workbench.open_bench(self.db_path)
        self.log_db = session_log.open_log(self.log_path)
        self.token: str | None = None
        self._receipt: dict | None = None
        self.setObjectName("personalBench")
        self._build_ui()
        self._resume_receipt()
        self.refresh()
        self.destroyed.connect(self._close_db)

    def _resume_receipt(self) -> None:
        """Resume an applied receipt so restore remains available after reopen."""
        receipt = workbench.latest(self.db, "applied")
        current = workbench.status(self.db)
        if receipt is not None and receipt.get("applied_revision") == current.get("revision"):
            self._receipt = receipt
            self.token = receipt["id"]

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        card = Card(margins=20)
        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(icons.tile("flask", theme.LINK, theme.ACCENT_SOFT, size=42))
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(h2(pick("تدريب أوفلاين على دورة الأمان (محاكاة محلية)", "Offline Coding Safety Sandbox (Local Simulation)")))
        titles.addWidget(muted(pick(
            "مساحة تدريب على قاعدة محلية فقط: جرّب المعاينة، بعدين التنفيذ، بعدين إعادة القراءة، بعدين الاسترجاع وتصدير السجل من غير اتصال بأي عربية.",
            "Local DB sandbox only: practice Preview -> Apply -> Read back -> Restore and export logs without touching any vehicle.",
        )))
        head.addLayout(titles, 1)
        self.state_pill = Pill(pick("محاكاة محلية", "Local Sandbox"), theme.SYNTHETIC, theme.SYNTHETIC_SOFT)
        head.addWidget(self.state_pill)
        card.lay.addLayout(head)
        card.lay.addWidget(hline())

        form = QFormLayout()
        form.setSpacing(10)
        self.value = QComboBox()
        self.value.addItem(pick("إضاءة الترحيب: تشغيل", "Welcome light: On"), "on")
        self.value.addItem(pick("إضاءة الترحيب: إيقاف", "Welcome light: Off"), "off")
        form.addRow(pick("الإعداد التجريبي", "Demo feature"), self.value)
        self.value.currentIndexChanged.connect(self._value_changed)
        card.lay.addLayout(form)

        actions = QWidget()
        actions.setObjectName("cardRow")
        row = QHBoxLayout(actions)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(10)
        self.preview_button = QPushButton(pick("1. معاينة", "1. Preview"))
        self.apply_button = QPushButton(pick("2. تنفيذ المحاكاة", "2. Apply"))
        self.apply_button.setObjectName("primary")
        self.readback_button = QPushButton(pick("3. إعادة القراءة", "3. Read back"))
        self.restore_button = QPushButton(pick("استرجاع الأصل", "Restore"))
        self.export_log_button = QPushButton(pick("تصدير السجل (JSON)", "Export log"))
        self.export_log_button.setObjectName("link")
        self.open_exports_button = QPushButton(pick("فتح المجلد", "Open folder"))
        self.open_exports_button.setObjectName("link")
        self.preview_button.clicked.connect(self.preview)
        self.apply_button.clicked.connect(self.apply)
        self.readback_button.clicked.connect(self.readback)
        self.restore_button.clicked.connect(self.restore)
        self.export_log_button.clicked.connect(self._export_log_dialog)
        self.open_exports_button.clicked.connect(self._open_exports_folder)
        for btn in (self.preview_button, self.apply_button, self.readback_button, self.restore_button):
            btn.setCursor(Qt.PointingHandCursor)
            row.addWidget(btn)
        row.addStretch(1)
        self.open_exports_button.setCursor(Qt.PointingHandCursor)
        self.export_log_button.setCursor(Qt.PointingHandCursor)
        row.addWidget(self.export_log_button)
        row.addWidget(self.open_exports_button)
        card.lay.addWidget(actions)

        card.lay.addWidget(hline())
        self.status_label = wrap("", color=theme.TEXT)
        card.lay.addWidget(self.status_label)
        self.apply_button.setEnabled(False)
        self.restore_button.setEnabled(False)

        root.addWidget(card)
        root.addStretch(1)

    def _value_changed(self) -> None:
        if self._receipt is None or self._receipt.get("state") == "preview":
            self.token = None
            self._receipt = None
            self.apply_button.setEnabled(False)
            self.restore_button.setEnabled(False)
            self._show(pick("غيّر القيمة ثم اضغط معاينة.", "Value changed; press Preview again."))

    def _show(self, text: str) -> None:
        self.status_label.setText(text)

    def refresh(self) -> dict:
        current = workbench.status(self.db)
        applied = bool(self.token and self._receipt and self._receipt.get("state") == "applied"
                       and self._receipt.get("applied_revision") == current["revision"])
        self.restore_button.setEnabled(applied)
        self._show(pick(f"الحالة: {_value_words(current['value'])} · الإصدار {current['revision']}\nالسلوك الفعلي: غير مُختبر",
                        f"Status: {_value_words(current['value'])} · revision {current['revision']}\nPhysical behavior: untested"))
        return current

    def preview(self) -> dict | None:
        try:
            self._receipt = workbench.preview(self.db, self.value.currentData())
            self.token = self._receipt["id"]
            self.apply_button.setEnabled(True)
            self.restore_button.setEnabled(False)
            self._show(pick(f"تمت المعاينة: من {_value_words(self._receipt['original'])} إلى {_value_words(self._receipt['desired'])}\nالرمز: {self.token}",
                            f"Previewed: {_value_words(self._receipt['original'])} → {_value_words(self._receipt['desired'])}\nToken: {self.token}"))
            return self._receipt
        except (ValueError, OSError, sqlite3.Error) as exc:
            self._show(str(exc))
            return None

    def _record_transition(self, receipt: dict, action: str) -> None:
        if self.log_db is None:
            return
        before = receipt["original"] if action == "apply" else receipt["desired"]
        after = receipt["readback"] if action == "apply" else receipt["restored"]
        session_log.import_event(self.log_db, {
            "session_id": "local_bench",
            "request_id": f"{receipt['id']}:{action}",
            "action": action,
            "feature": "welcome_light",
            "before_value": before,
            "after_value": after,
            "write_status": "ok",
            "readback_value": after,
            "readback_status": "ok",
            "behavior_status": "untested",
            "origin": "local_bench_simulator",
        })

    def apply(self) -> dict | None:
        if not self.token:
            return None
        try:
            self._receipt = workbench.change(self.db, self.token, "apply")
            self._record_transition(self._receipt, "apply")
            self.apply_button.setEnabled(False)
            self.refresh()
            return self._receipt
        except (ValueError, OSError, sqlite3.Error) as exc:
            self._show(str(exc))
            return None

    def readback(self) -> dict:
        try:
            result = workbench.readback(self.db, self.token)
            self._show(pick(f"إعادة القراءة: {_value_words(result['value'])} · الإصدار {result['revision']}\nالسلوك الفعلي: غير مُختبر",
                            f"Read back: {_value_words(result['value'])} · revision {result['revision']}\nPhysical behavior: untested"))
            return result
        except (ValueError, OSError, sqlite3.Error) as exc:
            self._show(str(exc))
            return {}

    def restore(self) -> dict | None:
        if not self.token:
            return None
        try:
            self._receipt = workbench.change(self.db, self.token, "restore")
            self._record_transition(self._receipt, "restore")
            self.refresh()
            return self._receipt
        except (ValueError, OSError, sqlite3.Error) as exc:
            self._show(str(exc))
            return None

    def export_log(self, out_path: str | Path) -> Path:
        return session_log.export_session_json(self.log_db, "local_bench", out_path)

    def _open_exports_folder(self) -> None:
        folder = remembered_dir("export") or user_exports_dir()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _export_log_dialog(self) -> None:
        suggested = str(default_save_path("simulation_log.json", "export"))
        name, _ = QFileDialog.getSaveFileName(self, pick("حفظ سجل المحاكاة", "Save simulation log"),
                                              suggested, "JSON (*.json)")
        if not name:
            return
        remember_dir("export", name)
        try:
            saved = self.export_log(Path(name))
            self._show(pick(f"تم حفظ السجل في {saved}", f"Saved simulation log to {saved}"))
        except (OSError, ValueError, sqlite3.Error) as exc:
            self._show(str(exc))

    def _close_db(self, *_args) -> None:
        if self.db is not None:
            self.db.close()
            self.db = None
        if self.log_db is not None:
            self.log_db.close()
            self.log_db = None

    def closeEvent(self, event) -> None:
        self._close_db()
        super().closeEvent(event)
