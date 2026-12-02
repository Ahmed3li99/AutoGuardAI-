"""Advanced import (Arabic / English): file selection, preview, column mapping, validation, provenance."""
from __future__ import annotations

from html import escape
from pathlib import Path

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ai.explain import display_name, import_error, quality_warning
from app import theme
from app.i18n import lang, pick, tr
from app.samples import sample_choices
from app.state import AppState, Worker
from app.widgets.common import fill_table, h1, muted, readonly_table, signal_label
from core.data_sources.base import DataSourceError
from core.data_sources.files import RecordedFileSource
from core.data_sources.synthetic_demo import SCENARIOS, SyntheticDemoDataSource
from core.mapping import UNITS_BY_FIELD, ColumnMapping, ColumnRule
from core.paths import remember_dir, smart_open_dir
from core.schema import CANONICAL_FIELDS, NUMERIC_FIELDS, TIME_COL, TimeBasis

# Arabic and English names for where the data came from and its time base (T17: not the English enum labels).
ORIGIN_NAMES = {"recorded": ("تسجيل حقيقي", "Recorded"), "synthetic": ("بيانات تجريبية مولّدة", "Synthetic demo"),
                "live_obd": ("قراءة مباشرة من المحوّل", "Live OBD-II")}
BASIS_NAMES = {"absolute": ("تاريخ ووقت مسجّل", "Recorded timestamps"),
               "relative_recorded": ("وقت نسبي مسجّل", "Recorded relative time"),
               "synthetic_clock": ("ساعة تشغيل افتراضية (الملف بلا توقيت)", "Playback clock (no time in the file)")}
RAW_FMT = "{:.6g}"          # raw numbers as written (1650, not 1.65e+03)


class ImportPage(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.source: RecordedFileSource | SyntheticDemoDataSource | None = None
        self.pending = None   # (session, quality) validated but not yet saved

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        lay = QVBoxLayout(body)
        title = h1(pick("استيراد متقدم وجودة البيانات", "Advanced import and data quality"))
        title.setWordWrap(True)
        lay.addWidget(title)
        lay.addWidget(muted(pick(
            "افتح ملف CSV أو XLSX أو JSON مسجّل، أو رحلة من المكتبة، أو عرض تجريبي واضح العلامة. "
            "مفيش حاجة بتترفع لأي مكان؛ كل المعالجة على جهازك.",
            "Import a recorded CSV/XLSX/JSON file, a bundled sample trip, or a clearly labelled synthetic demo. "
            "Nothing is uploaded anywhere; all processing is local.")))
        b_open = self.b_open = QPushButton(pick("افتح ملف…", "Open file…"))
        b_open.setObjectName("primary")
        b_open.clicked.connect(self.open_file)
        self.samples = QComboBox()
        self._shrink_combo(self.samples)
        self._fill_samples()
        b_sample = self.b_sample = QPushButton(pick("افتح من المكتبة", "Load sample"))
        b_sample.clicked.connect(self.load_sample)
        self.scenario = QComboBox()
        self._shrink_combo(self.scenario)
        for scenario in SCENARIOS:
            self.scenario.addItem(display_name(f"synthetic:{scenario}", lang()), scenario)
        b_syn = self.b_syn = QPushButton(pick("افتح العرض التجريبي", "Load synthetic demo"))
        b_syn.clicked.connect(self.load_synthetic)
        sources = QGridLayout()
        sources.setColumnStretch(1, 1)
        for i, (label, combo, action) in enumerate((
            (pick("رحلة من المكتبة", "Bundled sample"), self.samples, b_sample),
            (pick("عرض تجريبي", "Synthetic demo"), self.scenario, b_syn),
        )):
            sources.addWidget(QLabel(label), i, 0)
            sources.addWidget(combo, i, 1)
            sources.addWidget(action, i, 2)
            combo.setAccessibleName(label)
        lay.addWidget(b_open, 0, Qt.AlignLeading)
        lay.addLayout(sources)

        self.info = QLabel(pick("لسه مفيش ملف مفتوح.", "No source loaded."))
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

        split = QSplitter(Qt.Vertical)
        tabs = QTabWidget()
        self.preview = readonly_table()
        tabs.addTab(self.preview, pick("الداتا الخام (أول 200 صف)", "Raw preview (first 200 rows)"))
        mapw = QWidget()
        ml = QVBoxLayout(mapw)
        trow = QGridLayout()
        trow.setColumnStretch(1, 1)
        self.time_col = QComboBox()
        self._shrink_combo(self.time_col)
        self.time_basis = QComboBox()
        self._shrink_combo(self.time_basis)
        self.time_basis.addItem(pick("وقت نسبي مسجّل (ثانية)", "Recorded relative time (s)"),
                                TimeBasis.RELATIVE_RECORDED.value)
        self.time_basis.addItem(pick("تاريخ ووقت مسجّل", "Recorded timestamps (date/time)"), TimeBasis.ABSOLUTE.value)
        self.time_unit = QComboBox()
        self.time_unit.addItems(["s", "ms", "min"])
        self.interval = QDoubleSpinBox()
        self.interval.setRange(0.01, 3600)
        self.interval.setValue(1.0)
        self.interval.setSuffix(pick(" ث/صف", " s/row"))
        for i, (label, control) in enumerate((
            (pick("عمود الوقت", "Time column"), self.time_col),
            (pick("نوع التوقيت", "Time format"), self.time_basis),
            (pick("الفاصل لو مفيش وقت", "Interval without timestamps"), self.interval),
        )):
            trow.addWidget(QLabel(label), i, 0)
            trow.addWidget(control, i, 1)
            control.setAccessibleName(label)
        trow.addWidget(self.time_unit, 1, 2)
        self.time_unit.setAccessibleName(pick("وحدة الوقت", "Time unit"))
        ml.addLayout(trow)
        self.map_table = QTableWidget()
        self.map_table.setColumnCount(4)
        self.map_table.setHorizontalHeaderLabels([pick("عمود الملف", "Source column"), pick("الإشارة", "Signal"),
                                                  pick("وحدة الملف", "Source unit"), pick("ملاحظة", "Note")])
        self.map_table.verticalHeader().setVisible(False)
        self.map_table.setMinimumHeight(120)
        ml.addWidget(self.map_table)
        self.map_desc = muted("")
        ml.addWidget(self.map_desc)
        tabs.addTab(mapw, pick("ربط الأعمدة", "Column mapping"))
        split.addWidget(tabs)

        qbox = QGroupBox(pick("تقرير التحقق", "Validation report"))
        ql = QVBoxLayout(qbox)
        self.q_summary = QLabel(pick("لسه مااتحققش.", "Not validated."))
        self.q_summary.setWordWrap(True)
        self.q_table = readonly_table()
        self.q_table.setMinimumHeight(110)               # a few signals visible, never only the header
        self.q_warn = QPlainTextEdit()
        self.q_warn.setReadOnly(True)
        self.q_warn.setMaximumHeight(110)
        ql.addWidget(self.q_summary)
        ql.addWidget(self.q_table)
        ql.addWidget(self.q_warn)
        split.addWidget(qbox)
        lay.addWidget(split, 1)

        brow = QHBoxLayout()
        self.b_validate = QPushButton(pick("طبّق الربط واتحقق", "Apply mapping && validate"))
        self.b_validate.clicked.connect(self.validate)
        self.b_use = QPushButton(pick("احفظ الجلسة وحلّلها", "Save && analyse session"))
        self.b_use.setObjectName("primary")
        self.b_use.clicked.connect(self.use_session)
        self.b_validate.setEnabled(False)
        self.b_use.setEnabled(False)
        brow.addStretch()
        brow.addWidget(self.b_validate)
        brow.addWidget(self.b_use)
        outer.addLayout(brow)

    @staticmethod
    def _shrink_combo(combo: QComboBox) -> None:
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(14)

    # ---- loading --------------------------------------------------------
    def _fill_samples(self) -> None:
        self.samples.clear()
        for label, path in sample_choices():           # the same library as Home (T17)
            self.samples.addItem(label, path)

    def open_file(self) -> None:
        start_dir = str(smart_open_dir("trip_data"))
        path, _ = QFileDialog.getOpenFileName(
            self, tr("card_file_title"), start_dir, pick("داتا عربية", "Vehicle data") + " (*.csv *.xlsx *.xls *.json *.txt)")
        if path:
            remember_dir("trip_data", path)
            self._load_path(Path(path))

    def load_sample(self) -> None:
        p = self.samples.currentData()
        if p:
            self._load_path(Path(p))

    def _set_loading(self, on: bool) -> None:
        """One file at a time: the load buttons are off while a file is being read (T17, check 7)."""
        for b in (self.b_open, self.b_sample, self.b_syn):
            b.setEnabled(not on)

    def _load_path(self, path: Path) -> None:
        self.source = RecordedFileSource(path)
        reading = pick(f"بيقرا {path.name}…", f"Reading {path.name}…")
        self.info.setText(reading)
        self._set_loading(True)
        self._clear()                     # nothing from the previous file stays ready to save
        self.state.busy_changed.emit(True, reading)
        w = Worker(lambda: self.source.raw)
        w.signals.finished.connect(self._raw_loaded)
        w.signals.failed.connect(self._load_failed)
        self.state.pool.start(w)

    def _clear(self) -> None:
        self.pending = None
        self.b_use.setEnabled(False)
        self.b_validate.setEnabled(False)
        for t in (self.preview, self.q_table, self.map_table):
            t.setRowCount(0)
        self.preview.setColumnCount(0)                   # no column names of the previous file either
        self.q_summary.setText(pick("لسه مااتحققش.", "Not validated."))
        self.q_warn.clear()

    def _load_failed(self, msg: str) -> None:
        failed = pick("فشل الاستيراد", "Import failed")
        self.state.busy_changed.emit(False, failed)
        self._set_loading(False)
        # In the page, where the file was chosen: no blocking window with Qt's English OK button (T17).
        self.info.setText(f"{failed}: {import_error(msg, lang())}")
        self.source = None

    def _raw_loaded(self, raw: pd.DataFrame) -> None:
        self.state.busy_changed.emit(False, pick("اتقرا الملف.", "File read."))
        self._set_loading(False)
        src = self.source
        fill_table(self.preview, raw, 200, RAW_FMT)
        m = src.mapping
        source = (pick(f" (المصدر: {m.dataset_id})", f" (dataset: {m.dataset_id})") if m.dataset_id
                  else pick(" (مصدر غير معروف — راجع الربط)", " (unknown source — review the mapping)"))
        # One fact per line, each starting with its own label, so Arabic and file names do not interleave.
        self.info.setText("<br>".join([
            pick("الملف: ", "File: ") + f"<b dir='ltr'>{escape(src.name)}</b>",
            pick(f"الحجم: {len(raw)} صف × {raw.shape[1]} عمود", f"Size: {len(raw)} rows × {raw.shape[1]} columns"),
            pick("الربط المكتشف: ", "Detected mapping: ") + f"<b dir='ltr'>{escape(m.mapping_id)}</b>{source}"]))
        self._show_mapping(list(raw.columns), m)
        self.b_validate.setEnabled(True)
        self.validate()

    def load_synthetic(self) -> None:
        self.source = SyntheticDemoDataSource(self.scenario.currentData())
        s = self.source.read_session()
        labels = {field: signal_label(field) for field in s.signals}
        labels[TIME_COL] = pick("وقت التشغيل (ث)", "Playback time (s)")
        fill_table(self.preview, s.data.rename(columns=labels), 200, RAW_FMT)
        self.map_table.setRowCount(0)
        self.map_desc.setText(pick("العرض التجريبي بيستخدم الإشارات القياسية مباشرة.",
                                   "Synthetic demo uses canonical signals directly."))
        demo = pick("عرض تجريبي", "SYNTHETIC DEMO")
        scenario_name = display_name(self.source.name, lang())
        self.info.setText(f"<b style='color:{theme.SYNTHETIC}'>{demo}</b> · {escape(scenario_name)}. " + pick(
            "قيم مولّدة، مش عربية حقيقية. الأعطال المصطنعة مكتوبة في الملاحظات.",
            "Generated values, not a real vehicle. Injected events are listed in the notes."))
        self.b_validate.setEnabled(False)
        self._show_quality(s, self.source.quality)

    # ---- mapping editor -------------------------------------------------
    def _show_mapping(self, columns: list[str], m: ColumnMapping) -> None:
        self.time_col.clear()
        self.time_col.addItem(pick("(مفيش — ساعة تشغيل افتراضية)", "(none — synthetic playback clock)"), None)
        for c in columns:
            self.time_col.addItem(c, c)
        if m.time_column in columns:
            self.time_col.setCurrentIndex(columns.index(m.time_column) + 1)
            self.time_basis.setCurrentIndex(0 if m.time_basis == TimeBasis.RELATIVE_RECORDED else 1)
            self.time_unit.setCurrentText(m.time_unit)
        self.interval.setValue(m.playback_interval_s)
        rules = m.resolved_columns(columns)
        self.map_table.setRowCount(len(columns))
        for i, c in enumerate(columns):
            self.map_table.setItem(i, 0, _ro_item(c))
            fbox = QComboBox()
            fbox.addItem(pick("تجاهل", "ignore"), None)
            for f in NUMERIC_FIELDS:                     # readable names; the field id is the item data
                fbox.addItem(signal_label(f), f)
            ubox = QComboBox()
            note = ""
            if c in rules:
                fbox.setCurrentIndex(max(0, fbox.findData(rules[c].to)))
                ubox.addItems(UNITS_BY_FIELD.get(rules[c].to, [rules[c].unit]))
                unit = rules[c].unit
                if ubox.findText(unit) < 0:
                    ubox.addItem(unit)
                ubox.setCurrentText(unit)
                note = pick("الوحدة متخمّنة — اتأكد منها", "unit INFERRED — verify") if rules[c].unit_inferred else ""
            fbox.currentIndexChanged.connect(lambda _i, fb=fbox, ub=ubox: self._field_changed(fb.currentData(), ub))
            self.map_table.setCellWidget(i, 1, fbox)
            self.map_table.setCellWidget(i, 2, ubox)
            self.map_table.setItem(i, 3, _ro_item(note))
        self.map_table.resizeColumnsToContents()
        self.map_desc.setText(m.description)

    @staticmethod
    def _field_changed(field: str | None, ubox: QComboBox) -> None:
        ubox.clear()
        if field is not None:
            ubox.addItems(UNITS_BY_FIELD.get(field, [CANONICAL_FIELDS[field].unit]))
            ubox.setCurrentText(CANONICAL_FIELDS[field].unit)

    def _mapping_from_ui(self) -> ColumnMapping:
        base = self.source.mapping
        rules = {}
        used = set()
        for i in range(self.map_table.rowCount()):
            col = self.map_table.item(i, 0).text()
            f = self.map_table.cellWidget(i, 1).currentData()
            u = self.map_table.cellWidget(i, 2).currentText()
            if f is None:                                # ignored column
                continue
            if f in used:
                raise ValueError(pick(f"الإشارة «{signal_label(f)}» مربوطة بأكتر من عمود.",
                                      f"Signal “{signal_label(f)}” is mapped from more than one column."))
            used.add(f)
            prev = base.resolved_columns([col]).get(col)
            inferred = bool(prev and prev.to == f and prev.unit == u and prev.unit_inferred)
            rules[col] = ColumnRule(f, u, inferred)
        tcol = self.time_col.currentData()
        changed = (rules != base.resolved_columns(list(self.source.raw.columns)) or tcol != base.time_column)
        return ColumnMapping(
            mapping_id=base.mapping_id + ("+manual" if changed else ""), dataset_id=base.dataset_id,
            description=base.description, detect_columns=base.detect_columns, time_column=tcol,
            time_basis=TimeBasis(self.time_basis.currentData()) if tcol else TimeBasis.SYNTHETIC_CLOCK,
            time_unit=self.time_unit.currentText(), playback_interval_s=self.interval.value(), columns=rules)

    # ---- validation -----------------------------------------------------
    def validate(self) -> None:
        if not isinstance(self.source, RecordedFileSource):
            return
        try:
            self.source.set_mapping(self._mapping_from_ui())
            s = self.source.read_session()
        except (DataSourceError, ValueError) as e:
            failed = pick("فشل التحقق", "Validation failed")
            self.q_summary.setText(f"<span style='color:{theme.WARNING}'>{failed}: {e}</span>")
            self.b_use.setEnabled(False)
            return
        self._show_quality(s, self.source.quality)

    def _show_quality(self, session, q) -> None:
        self.pending = (session, q)
        d = q.to_dict()
        color = {"OK": theme.OK, "Warnings": theme.ATTENTION}.get(d["status"], theme.WARNING)
        # The quality of the FILE, never worded like the health of the car (check 6).
        status = {"OK": pick("صالحة", "usable"), "Warnings": pick("صالحة مع تحذيرات", "usable with warnings"),
                  "Unusable": pick("غير صالحة للاستخدام", "unusable")}.get(d["status"], d["status"])
        counts = pick(
            f"{d['rows']} صف · {d['duration_s']:.0f} ث · الفاصل الوسيط {d['median_dt_s']} ث · "
            f"انقطاعات {d['n_gaps']} · صفوف مكررة {d['duplicate_rows']}",
            f"{d['rows']} rows · {d['duration_s']:.0f} s · median Δt {d['median_dt_s']} s · "
            f"gaps {d['n_gaps']} · duplicate rows {d['duplicate_rows']}")
        origin = pick(*ORIGIN_NAMES.get(session.meta.origin.value, (session.meta.origin.label,) * 2))
        basis = pick(*BASIS_NAMES.get(session.meta.time_basis.value, (session.meta.time_basis.label,) * 2))
        self.q_summary.setText(
            f"{pick('جودة الملف:', 'File quality:')} <b style='color:{color}'>{status}</b> · {origin} · "
            f"{basis} · {counts}")
        rows = pd.DataFrame([{pick("الإشارة", "Signal"): signal_label(s["name"]), pick("الوحدة", "Unit"): s["unit"],
                              pick("قراءات موجودة", "Readings present"): s["present"],
                              pick("ناقص %", "Missing %"): round(100 * s["missing_rate"], 1),
                              pick("خارج المدى", "Invalid"): s["invalid_out_of_range"],
                              pick("أخطاء قراءة", "Parse errors"): s["parse_failures"],
                              pick("الأقل", "Min"): s["min"], pick("الوسيط", "Median"): s["median"],
                              pick("الأعلى", "Max"): s["max"]} for s in d["signals"]])
        fill_table(self.q_table, rows, float_fmt="{:.4g}")
        unmapped = pick("أعمدة مش مربوطة", "Unmapped columns")
        none = [f"• {pick('مفيش', 'none')}"]
        self.q_warn.setPlainText("\n".join([pick("تحذيرات:", "Warnings:")]
                                           + ([f"• {quality_warning(w, lang(), signal_label)}" for w in d["warnings"]] or none)
                                           + ["", pick("ملاحظات:", "Notes:")]
                                           + [f"• {n}" for n in session.meta.notes]
                                           + ([f"• {unmapped}: {', '.join(d['unmapped_columns'])}"]
                                              if d["unmapped_columns"] else [])))
        self.b_use.setEnabled(d["status"] != "Unusable")

    def use_session(self) -> None:
        if not self.pending:
            return
        session, q = self.pending
        sid = self.state.repo.save_session(session, q.to_dict(), self.state.repo.get_setting("active_vehicle_id"))
        self.state.set_session(session, q.to_dict(), sid)
        self.state.history_changed.emit()
        self.state.run_analysis_async()
        dlg = self.window()
        if hasattr(dlg, "accept"):
            dlg.accept()                     # opened inside the "advanced import" dialog
        main = dlg.parent() if dlg.parent() is not None else dlg
        if hasattr(main, "navigate"):
            main.navigate("results")


def _ro_item(text: str):
    from PySide6.QtWidgets import QTableWidgetItem
    it = QTableWidgetItem(text)
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    return it
