"""Report: export PDF (Arabic or English) and CSV files."""
from __future__ import annotations

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ai.case_result import build_case_result
from ai.explain import display_name, findings_frame
from app.i18n import lang, pick, tr
from app.state import AppState, Worker
from app.widgets.common import Card, button, h1, muted, wrap
from core.paths import default_save_path, remember_dir
from reporting.csv_export import export_diagnostic_csv, export_result_csv, export_session_csv
from reporting.pdf_export import build_pdf_report


def _save_file(path: str, write):
    """Only replace a previous export after the new document is complete."""
    target = Path(path)
    with NamedTemporaryFile(dir=target.parent, suffix=target.suffix, delete=False) as f:
        temp = Path(f.name)
    try:
        write(temp)
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return target


class _WrappedStatus(QTextEdit):
    """Read-only, keyboard-selectable status text that wraps unbroken paths inside the viewport."""

    def __init__(self):
        super().__init__()
        self.setObjectName("reportStatus")
        self.setAcceptRichText(False)
        self.setReadOnly(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTabChangesFocus(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(0)
        self.document().setDocumentMargin(0)
        self.setFixedHeight(0)
        self.hide()

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, value: str) -> None:
        self.setPlainText(value)
        if not value:
            self.setFixedHeight(0)
            self.hide()
            return
        self.show()
        self._sync_height()

    def clear(self) -> None:
        self.setText("")

    def _sync_height(self) -> None:
        if not self.toPlainText():
            self.setFixedHeight(0)
            return
        width = max(120, self.viewport().width())
        self.document().setTextWidth(width)
        self.setFixedHeight(int(self.document().size().height()) + 4)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_height()


class ReportPage(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self._pending_pdf = None
        self._pdf_session = None
        self._saved_path = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        outer.addWidget(self.scroll)
        body = QWidget()
        self.scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(36, 28, 36, 28)
        lay.setSpacing(16)
        lay.addWidget(h1(tr("report_title")))
        c = Card()
        self.cur = wrap("", 11.5, True)
        c.lay.addWidget(self.cur)
        self.hint = muted("")
        c.lay.addWidget(self.hint)
        self.home = button(tr("nav_home"), "link", lambda: self.window().navigate("home"))
        c.lay.addWidget(self.home)
        row = QHBoxLayout()
        language_label = QLabel(tr("report_lang"))
        row.addWidget(language_label)
        self.rlang = QComboBox()
        language_label.setBuddy(self.rlang)
        self.rlang.setAccessibleName(language_label.text())
        self.rlang.addItem("العربية", "ar")
        self.rlang.addItem("English", "en")
        self.rlang.setCurrentIndex(0 if lang() == "ar" else 1)
        row.addWidget(self.rlang)
        row.addStretch()
        c.lay.addLayout(row)
        btns = QGridLayout()
        self.b_pdf = button(tr("export_pdf"), "primary", self.export_pdf)
        self.b_find = button(tr("export_csv_findings"), "", self.export_findings)
        self.b_data = button(tr("export_csv_data"), "", self.export_data)
        self.b_codes = button(pick("أكواد الأعطال (CSV)", "Trouble codes (CSV)"), "", self.export_codes)
        self.b_result = button(pick("النتيجة (CSV)", "Result (CSV)"), "", self.export_result)
        btns.addWidget(self.b_pdf, 0, 0, 1, 2)
        for i, b in enumerate((self.b_result, self.b_find, self.b_data, self.b_codes)):
            btns.addWidget(b, i // 2 + 1, i % 2)
        c.lay.addLayout(btns)
        self.last = _WrappedStatus()
        c.lay.addWidget(self.last)
        self.open_saved = button(pick("افتح الملف المحفوظ", "Open saved file"), "link", self._open_saved)
        self.open_saved.hide()
        c.lay.addWidget(self.open_saved)
        lay.addWidget(c)
        lay.addStretch()
        state.session_changed.connect(self._session_changed)
        state.analysis_changed.connect(self.refresh)
        self.refresh()

    def _session_changed(self) -> None:
        self._saved_path = None
        self.open_saved.hide()
        if self._pending_pdf is None:
            self.last.clear()
        self.refresh()

    def refresh(self) -> None:
        s = self.state.session
        on = s is not None
        ready = on and self._pending_pdf is None
        self.rlang.setEnabled(ready)
        self.b_pdf.setEnabled(ready)
        self.b_data.setEnabled(ready)
        self.b_find.setEnabled(ready and self.state.result is not None)
        self.b_result.setEnabled(ready)
        has_scan = on and bool(s.meta.diagnostic_scan)
        no_scan_msg = pick(
            "لا يوجد فحص أكواد محفوظ مع هذه الجلسة (زر «أكواد الأعطال» معطّل).",
            "No diagnostic scan was saved with this session (Trouble codes export is disabled).",
        )
        self.b_codes.setEnabled(ready and has_scan)
        self.b_codes.setToolTip("" if has_scan else no_scan_msg)
        self.cur.setText(display_name(s.meta.source_name, lang()) if on else tr("no_trip"))
        self.home.setVisible(not on)
        if not on:
            hints = [pick("افتح رحلة من الرئيسية لبدء التصدير.", "Open a trip from Home to export.")]
        else:
            hints = []
            if self.state.result is None:
                hints.append(pick("حلّل الرحلة أولًا لتصدير الملاحظات.", "Analyse the trip first to export findings."))
            if not has_scan:
                hints.append(no_scan_msg)
        self.hint.setText("\n".join(hints))

    def _ask(self, default: str, filt: str) -> str | None:
        stem = Path(self.state.session.meta.source_name.replace(":", "_")).stem
        suggested = default_save_path(f"{stem}_{default}", "report")
        path, _ = QFileDialog.getSaveFileName(self, tr("report_title"), str(suggested), filt)
        if path:
            remember_dir("report", path)
        return path or None

    def _done(self, path) -> None:
        self._saved_path = Path(path)
        self.last.setText(f"{tr('saved_to')} {path}")
        self.open_saved.show()

    def _open_saved(self) -> None:
        try:
            os.startfile(str(self._saved_path))
        except OSError as exc:
            self.last.setText(pick("اتحفظ الملف، لكن تعذّر فتحه.", "File saved, but it could not be opened.")
                              + f"\n{self._saved_path}\n{exc}")

    def _save_failed(self, path, reason) -> None:
        self.open_saved.hide()
        self._saved_path = None
        self.last.setText(pick("تعذّر حفظ الملف. جرّب مسار تاني أو اقفل الملف المفتوح.",
                               "Could not save the file. Try another location or close the open file.")
                          + f"\n{path}\n{reason}")

    def _csv(self, name, write) -> None:
        path = self._ask(name, "CSV (*.csv)")
        if path:
            try:
                saved = _save_file(path, write)
            except Exception as exc:
                self._save_failed(path, exc)
            else:
                self._done(saved)

    def _pdf_done(self, path) -> None:
        origin, self._pdf_session = self._pdf_session, None
        self._pending_pdf = None
        self.refresh()
        if self.state.session is origin:
            self._done(path)
        else:
            self.last.setText(f"{display_name(origin.meta.source_name, lang())}\n{tr('saved_to')} {path}")

    def _pdf_failed(self, reason) -> None:
        origin, self._pdf_session = self._pdf_session, None
        path, self._pending_pdf = self._pending_pdf, None
        self.refresh()
        self._save_failed(path, reason)
        if self.state.session is not origin:
            self.last.setText(f"{display_name(origin.meta.source_name, lang())}\n{self.last.text()}")

    def export_pdf(self) -> None:
        path = self._ask("report.pdf", "PDF (*.pdf)")
        if not path:
            return
        st = self.state
        args = (st.session, st.quality, st.result, st.session_id, st.vehicle_profile(), self.rlang.currentData())
        self._pending_pdf = path
        self._pdf_session = st.session
        self.refresh()
        self.open_saved.hide()
        self.last.setText(pick("جارٍ حفظ تقرير PDF…", "Saving PDF report…")
                          + "\n" + display_name(st.session.meta.source_name, lang()))
        w = Worker(_save_file, path, lambda temp: build_pdf_report(temp, *args))
        w.signals.finished.connect(self._pdf_done)
        w.signals.failed.connect(self._pdf_failed)
        self.state.pool.start(w)

    def export_findings(self) -> None:
        def write(path):
            df = findings_frame(self.state.findings, self.rlang.currentData())
            df.insert(0, "data_origin", self.state.session.meta.origin.value)
            df.to_csv(path, index=False, encoding="utf-8-sig")
        self._csv("findings.csv", write)

    def export_result(self) -> None:
        """The one case result (T13): status, the four axes, conflicts and each conclusion's evidence."""
        def write(path):
            st = self.state
            case = build_case_result(st.findings, st.result, st.session, st.quality)
            export_result_csv(case, st.session, path, st.session_id, self.rlang.currentData())
        self._csv("result.csv", write)

    def export_codes(self) -> None:
        self._csv("trouble_codes.csv", lambda path: export_diagnostic_csv(self.state.session, path, self.state.session_id))

    def export_data(self) -> None:
        self._csv("data.csv", lambda path: export_session_csv(self.state.session, path))
