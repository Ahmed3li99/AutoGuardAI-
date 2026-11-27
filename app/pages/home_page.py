"""Home: choose a data source (file / sample / demo / live car) and reopen past trips."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QScrollArea, QVBoxLayout, QWidget)

from app import icons, theme
from app.i18n import lang, pick, tr
from app.state import AppState
from ai.explain import display_name, scan_brief
from app.widgets.common import Card, button, fill_table, h1, h2, hline, readonly_table, wrap
from core.data_sources.files import RecordedFileSource
from core.data_sources.synthetic_demo import SyntheticDemoDataSource
from core.paths import SAMPLE_DIR, resource_root

SAMPLE_LABELS = {
    "toyota_carobd_long10.csv": ("رحلة طويلة على الطريق (41 دقيقة)", "Long highway trip (41 min)"),
    "toyota_carobd_ufpe7.csv": ("رحلة داخل الجامعة، سرعة قليلة (19 دقيقة)", "Campus trip, low speed (19 min)"),
    "toyota_carobd_idle3.csv": ("العربية واقفة والمحرك شغال (11 دقيقة)", "Parked, engine idling (11 min)"),
    "dieselobd_test_excerpt_3000rows.xlsx": ("عربيات ديزل — ملف Excel بدون وقت", "Diesel cars — Excel file without time"),
}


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

        title = h1(pick("مساحة الفحص", "Inspection workspace"))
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
        order = list(SAMPLE_LABELS)
        files = [p for p in SAMPLE_DIR.glob("*") if p.suffix.lower() in (".csv", ".xlsx", ".json")
                 and p.name != "SAMPLES.json"]
        for p in sorted(files, key=lambda x: order.index(x.name) if x.name in order else len(order)):
            ar, en = SAMPLE_LABELS.get(p.name, (p.name, p.name))
            self.samples.addItem(pick(ar, en), str(p))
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
        hist.lay.addWidget(self.table)
        self.history_actions = QWidget()
        top = QHBoxLayout(self.history_actions)
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(button(tr("open"), "", self.open_selected))
        top.addWidget(button(tr("delete"), "", self.delete_selected))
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
        path, _ = QFileDialog.getOpenFileName(self, tr("card_file_title"), "",
                                              "Vehicle data (*.csv *.xlsx *.xls *.json *.txt)")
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
               pick("المدة", "Duration"): df["duration_s"].map(lambda s: f"{int(s) // 60} min"),
               pick("التنبيهات", "Alerts"): df["n_alerts"].fillna(0).astype(int).astype(str),
               pick("فحص الأكواد", "Code scan"): df["meta_json"].map(lambda m: scan_brief(m, lang()))}
        )[[pick("التاريخ", "Date"), pick("الرحلة", "Trip"), pick("النوع", "Type"), pick("المدة", "Duration"),
           pick("التنبيهات", "Alerts"), pick("فحص الأكواد", "Code scan")]] if len(df) else df.iloc[0:0, 0:0]
        fill_table(self.table, show)
        self.empty_history.setVisible(df.empty)
        self.table.setVisible(not df.empty)
        self.history_actions.setVisible(not df.empty)

    def _selected(self) -> int | None:
        rows = self.table.selectionModel().selectedRows()
        return int(self._ids[rows[0].row()]) if rows else None

    def open_selected(self) -> None:
        sid = self._selected()
        if sid is not None:
            self.state.open_saved_session(sid)
            self.window().navigate("results")  # type: ignore[attr-defined]

    def delete_selected(self) -> None:
        sid = self._selected()
        if sid is not None and QMessageBox.question(self, tr("delete"), tr("confirm_delete")) == QMessageBox.Yes:
            self.state.repo.delete_session(sid)
            if self.state.session_id == sid:
                self.state.session_id = None
            self.state.history_changed.emit()

    def delete_all(self) -> None:
        if QMessageBox.question(self, tr("delete_all"), tr("confirm_delete_all")) == QMessageBox.Yes:
            self.state.repo.delete_all_history()
            self.state.session_id = None
            self.state.history_changed.emit()
