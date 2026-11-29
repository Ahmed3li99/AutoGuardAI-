"""Home: choose a data source (file / sample / demo / live car) and reopen past trips."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ai.explain import display_name, scan_brief
from app import icons, theme
from app.i18n import lang, pick, tr
from app.samples import sample_choices
from app.state import AppState
from app.widgets.common import (
    Card,
    ask,
    button,
    fill_table,
    h1,
    h2,
    hline,
    readonly_table,
    trip_duration,
    wrap,
)
from core.data_sources.files import RecordedFileSource
from core.data_sources.synthetic_demo import SyntheticDemoDataSource
from core.paths import resource_root


class HomePage(QWidget):
    def __init__(self, state: AppState, open_live, open_advanced, open_cars=None):
        super().__init__()
        self.state = state
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(36, 28, 36, 28)
        lay.setSpacing(18)
        scroll.setWidget(body)
        outer.addWidget(scroll)

        title = h1(tr("nav_home"))                   # names the screen like its tab
        lay.addWidget(title)

        # The primary route is a live connection. Offline sources stay within reach.
        connect_panel = QFrame()
        connect_panel.setObjectName("connectPanel")
        connect_row = QHBoxLayout(connect_panel)
        connect_row.setContentsMargins(28, 20, 28, 20)
        connect_text = QVBoxLayout()
        connect_text.setSpacing(10)
        connect_text.addWidget(h2(pick("الاتصال بالعربية", "Connect your vehicle")))
        connect_text.addWidget(wrap(pick("وصّل محوّل OBD-II بالعربية والكمبيوتر علشان تقرأ الحساسات.",
                                         "Plug the OBD-II adapter into your vehicle and computer to read its sensors.")))
        actions = QHBoxLayout()
        actions.addWidget(button(pick("فتح الاتصال", "Open connection"), "connectAction", open_live))
        actions.addStretch()
        connect_text.addLayout(actions)
        connect_row.addLayout(connect_text, 1)
        connector = QLabel()
        connector.setPixmap(icons.pixmap_file(str(resource_root() / "app/assets/obd_port.svg"), 180))
        connect_row.addWidget(connector)
        lay.addWidget(connect_panel)

        profile = QHBoxLayout()
        profile.addWidget(icons.tile("car", theme.TEXT, theme.PRIMARY_SOFT))
        col = QVBoxLayout()
        self.car_lbl = wrap("", 11, True)
        self.car_sub = wrap("", 10, color=theme.MUTED)
        col.addWidget(self.car_lbl)
        col.addWidget(self.car_sub)
        profile.addLayout(col, 1)
        if open_cars:
            profile.addWidget(button(pick("إدارة السيارات", "Manage vehicles"), "", open_cars))
        lay.addLayout(profile)
        lay.addWidget(hline())

        files_card = Card()
        files_card.lay.addWidget(h2(pick("مصادر التسجيل", "Recording sources")))
        files_card.lay.addWidget(wrap(pick("ملف من عربيتك", "Your recording"), bold=True))
        file_row = QHBoxLayout()
        file_row.addWidget(button(tr("card_file_btn"), "", self.open_file))
        file_row.addWidget(button(tr("advanced_import"), "link", open_advanced))
        file_row.addStretch()
        files_card.lay.addLayout(file_row)
        files_card.lay.addWidget(hline())
        files_card.lay.addWidget(wrap(pick("تسجيل من المكتبة", "Sample recording"), bold=True))
        self.samples = QComboBox()
        for label, path in sample_choices():           # one library for Home and advanced import
            self.samples.addItem(label, path)
        files_card.lay.addWidget(self.samples)
        files_card.lay.addWidget(button(tr("card_sample_btn"), "", self.open_sample))
        files_card.lay.addWidget(hline())
        files_card.lay.addWidget(button(pick("تجربة بأعطال مصطنعة", "Run synthetic fault demo"), "link", self.open_demo))
        files_card.lay.addStretch()

        hist = Card()
        hist.lay.addWidget(h2(pick("سجل الجلسات", "Session history")))
        self.empty_history = wrap(pick("مفيش جلسات محفوظة لسه. بعد تسجيل العربية أو فتح ملف، الجلسة هتظهر هنا.",
                                       "No saved sessions yet. Record from your vehicle or open a file to start your history."),
                                  color=theme.MUTED)
        hist.lay.addWidget(self.empty_history)
        self.table = readonly_table()
        self.table.setMinimumHeight(150)
        self.table.doubleClicked.connect(lambda _: self.open_selected())
        self.table.installEventFilter(self)          # Enter opens, Delete deletes (keyboard, T17)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        hist.lay.addWidget(self.table)
        self.history_actions = QWidget()
        self.history_actions.setObjectName("cardRow")   # takes the card's colour, not the page's
        top = QHBoxLayout(self.history_actions)
        top.setContentsMargins(0, 0, 0, 0)
        self.b_open = button(tr("open"), "", self.open_selected)
        self.b_delete = button(tr("delete"), "", self.delete_selected)
        top.addWidget(self.b_open)
        top.addWidget(self.b_delete)
        top.addStretch()
        top.addWidget(button(tr("delete_all"), "danger", self.delete_all))
        hist.lay.addWidget(self.history_actions)
        hist.lay.addStretch()
        workspace = QHBoxLayout()
        workspace.setSpacing(20)
        workspace.addWidget(hist, 3)
        workspace.addWidget(files_card, 2)
        lay.addLayout(workspace)
        lay.addStretch()
        state.history_changed.connect(self.refresh)
        self.refresh()

    # ---- sources ---------------------------------------------------------
    def open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("card_file_title"), "", pick("داتا عربية", "Vehicle data") + " (*.csv *.xlsx *.xls *.json *.txt)")
        if path:
            self._go(RecordedFileSource(Path(path)))

    def open_sample(self) -> None:
        p = self.samples.currentData()
        if p:
            self._go(RecordedFileSource(Path(p)))

    def open_demo(self) -> None:
        self._go(SyntheticDemoDataSource("real_trip_faults"))

    def _go(self, source) -> None:
        self.state.load_source_async(source)
        self.window().navigate("results")  # type: ignore[attr-defined]

    # ---- history -----------------------------------------------------------
    def refresh_car(self) -> None:
        from ai.personal import has_personal_model, readiness
        repo = self.state.repo
        vid = repo.get_setting("active_vehicle_id")
        car = next((v for v in repo.list_vehicles() if v["id"] == vid), None)
        if car is None:
            self.car_lbl.setText(pick("مفيش عربية محددة", "No car selected"))
            self.car_sub.setText(pick("التحليل هيستخدم النموذج العام لحد ما تختار عربية لها تسجيلات مرجعية.",
                                      "Analysis uses the general model until a vehicle with a learned profile is selected."))
            return
        name = " ".join(str(x) for x in (car["name"], car["make"] or "", car["model"] or "") if x).strip()
        self.car_lbl.setText(pick("عربيتك: ", "Your car: ") + name)
        if has_personal_model(vid):
            self.car_sub.setText(pick("البرنامج اتعلّم عربيتك — رحلاتها بتتقارن بالطبيعي بتاعها هي.",
                                      "Learned — its trips are compared with what is normal for THIS car."))
        else:
            r = readiness(repo, vid)
            self.car_sub.setText(pick(
                f"لسه بيتعلّم: {r['trips']} من {r['need_trips']} رحلات مرجعية · {r['minutes']:.0f} من "
                f"{r['need_minutes']:.0f} دقيقة. لحد كده بيستخدم الموديل العام.",
                f"Still learning: {r['trips']} of {r['need_trips']} reference trips · {r['minutes']:.0f} of "
                f"{r['need_minutes']:.0f} min. Uses the general model until then."))

    def refresh(self) -> None:
        self.refresh_car()
        df = self.state.repo.list_sessions()
        self._ids = df["id"].tolist()
        origin = {"recorded": pick("مسجّلة", "Recorded"), "synthetic": pick("تجريبية", "Demo"),
                  "live_obd": pick("مباشر", "Live")}
        show = df.assign(
            **{pick("التاريخ", "Date"): df["created_at"].str.slice(0, 16),
               pick("الرحلة", "Trip"): df["source_name"].map(lambda n: display_name(n, lang())),
               pick("النوع", "Type"): df["origin"].map(origin),
               pick("المدة", "Duration"): [trip_duration(r) for r in df.itertuples()],
               pick("التنبيهات", "Alerts"): [_alerts_cell(r) for r in df.itertuples()],
               pick("فحص الأكواد", "Code scan"): df["meta_json"].map(lambda m: scan_brief(m, lang()))}
        )[[pick("التاريخ", "Date"), pick("الرحلة", "Trip"), pick("النوع", "Type"), pick("المدة", "Duration"),
           pick("التنبيهات", "Alerts"), pick("فحص الأكواد", "Code scan")]] if len(df) else df.iloc[0:0, 0:0]
        fill_table(self.table, show)
        if len(df):                                     # every column visible without side scrolling (T17)
            hdr = self.table.horizontalHeader()
            for c in range(self.table.columnCount()):
                hdr.setSectionResizeMode(c, QHeaderView.ResizeToContents)
            for c in (1, self.table.columnCount() - 1):  # trip name and code scan share the rest and elide
                hdr.setSectionResizeMode(c, QHeaderView.Stretch)
                for r in range(self.table.rowCount()):
                    item = self.table.item(r, c)
                    if item is not None:
                        item.setToolTip(item.text())
        self.empty_history.setVisible(df.empty)
        self.table.setVisible(not df.empty)
        self.history_actions.setVisible(not df.empty)
        self._selection_changed()

    def _selection_changed(self) -> None:
        has = self._selected() is not None             # Open and Delete act on a selected trip only
        self.b_open.setEnabled(has)
        self.b_delete.setEnabled(has)

    def eventFilter(self, obj, event) -> bool:
        from PySide6.QtCore import QEvent, Qt
        if obj is self.table and event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.open_selected()
                return True
            if event.key() == Qt.Key_Delete:
                self.delete_selected()
                return True
        return super().eventFilter(obj, event)

    def _selected(self) -> int | None:
        if not getattr(self, "_ids", None):
            return None
        rows = self.table.selectionModel().selectedRows()
        return int(self._ids[rows[0].row()]) if rows else None

    def open_selected(self) -> None:
        sid = self._selected()
        if sid is not None:
            self.state.open_saved_session(sid)
            self.window().navigate("results")  # type: ignore[attr-defined]

    def delete_selected(self) -> None:
        sid = self._selected()
        if sid is not None and ask(self, tr("delete"), tr("confirm_delete"), tr("delete")):
            self.state.repo.delete_session(sid)
            if self.state.session_id == sid:
                self.state.session_id = None
            self.state.history_changed.emit()

    def delete_all(self) -> None:
        if ask(self, tr("delete_all"), tr("confirm_delete_all"), tr("delete_all")):
            self.state.repo.delete_all_history()
            self.state.session_id = None
            self.state.history_changed.emit()


def _alerts_cell(row) -> str:
    """Never-analysed is not zero alerts (check 5); an outdated analysis says so instead of a count."""
    if row.last_run_id is None or row.last_run_id != row.last_run_id:      # None or NaN: no analysis saved
        return pick("لم تُحلَّل", "not analysed")
    if bool(getattr(row, "needs_reanalysis", False)):
        return pick("محتاجة إعادة تحليل", "needs re-analysis")
    return str(int(row.n_alerts))
