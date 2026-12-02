"""Main window: top bar with 4 screens, language toggle and settings."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ai.explain import count_ar
from app import icons, theme
from app.i18n import pick, set_lang, tr
from app.pages.ai_page import AIPage
from app.pages.home_page import HomePage
from app.pages.import_page import ImportPage
from app.pages.live_dialog import LiveDialog
from app.pages.report_page import ReportPage
from app.pages.results_page import ResultsPage
from app.pages.settings_page import SettingsPage
from app.pages.trip_page import TripPage
from app.state import AppState
from app.widgets.common import Pill, button, tell

SCREENS = ["home", "trip", "results", "report"]


NAV_ICONS = {"home": "home", "trip": "trip", "results": "results", "report": "report"}

class MainWindow(QMainWindow):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        screen = self.screen()
        if screen is not None:
            available = screen.availableGeometry()
            self.resize(min(1360, available.width() - 16), min(880, available.height() - 40))
        else:
            self.resize(1360, 880)
        state.error.connect(lambda msg: tell(self, tr("error"), msg, warning=True))
        state.busy_changed.connect(self._busy)
        state.session_changed.connect(self._mode)
        state.appearance_changed.connect(lambda _choice: self._apply_appearance())
        self._apply_theme()                       # T16: before the pages read their colours
        hints = QApplication.instance().styleHints()
        hints.colorSchemeChanged.connect(self._system_scheme_changed)
        self.build()

    # ---- construction (re-run on language change) ---------------------------
    def build(self) -> None:
        set_lang(self.state.lang)
        QApplication.instance().setLayoutDirection(Qt.RightToLeft if self.state.lang == "ar" else Qt.LeftToRight)
        self.setWindowTitle(tr("app_title"))
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame()
        header.setObjectName("header")
        self.header_layout = QGridLayout(header)
        self.header_layout.setContentsMargins(14, 0, 14, 0)
        self.header_layout.setSpacing(8)
        self.header_layout.setColumnStretch(1, 1)
        self.header_rows = tuple(QWidget(header) for _ in range(3))
        self.header_mode = None
        for row in self.header_rows:
            row.setObjectName("headerRow")
            inner = QHBoxLayout(row)
            inner.setContentsMargins(0, 0, 0, 0)
        self.brand_row, self.nav_row, self.utility_row = (row.layout() for row in self.header_rows)
        mark = QLabel()
        mark.setPixmap(icons.pixmap_file(icons.logo_path(64), 34))
        self.brand_row.addWidget(mark)
        brand = QLabel("AUTOGUARD")
        brand.setObjectName("brand")
        self.brand_row.addWidget(brand)
        self.brand_row.addStretch()
        self.nav_group = QButtonGroup(self)
        self.nav_buttons = {}
        for key in SCREENS:
            b = button(tr("nav_" + key), "nav")
            b.setIcon(icons.icon(NAV_ICONS[key], theme.ON_NAVY_MUTED, theme.ON_CHROME_STRONG, 18, pad=5))
            b.setIconSize(QSize(28, 18))
            b.setCheckable(True)
            b.setFocusPolicy(Qt.TabFocus)          # keyboard focus only: a click leaves no second "selected" frame
            b.clicked.connect(lambda _=False, k=key: self.navigate(k))
            self.nav_group.addButton(b)
            self.nav_buttons[key] = b
            self.nav_row.addWidget(b)
        self.nav_row.addStretch()
        self.mode_pill = Pill("")
        self.utility_row.addWidget(self.mode_pill, 0, Qt.AlignVCenter)
        lang_b = button(tr("lang_toggle"), "onNavy", self.toggle_lang)
        lang_b.setIcon(icons.icon("globe", theme.ON_NAVY, size=16))
        self.utility_row.addWidget(lang_b)
        self.coding_button = button(pick("تكويد السيارة", "Vehicle coding"), "onNavy", self.open_coding)
        self.utility_row.addWidget(self.coding_button)
        set_b = button(tr("settings"), "onNavy", self.open_settings)
        set_b.setIcon(icons.icon("settings", theme.ON_NAVY, size=16))
        self.utility_row.addWidget(set_b)
        root.addWidget(header)

        self.stack = QStackedWidget()
        self.pages = {
            "home": HomePage(self.state, self.open_live, self.open_advanced_import, self.open_cars,
                             open_mechanic=self.open_mechanic),
            "trip": TripPage(self.state),
            "results": ResultsPage(self.state, self.open_tech),
            "report": ReportPage(self.state),
        }
        for key in SCREENS:
            self.stack.addWidget(self.pages[key])
        root.addWidget(self.stack, 1)
        old = self.centralWidget()
        self.setCentralWidget(central)
        if old is not None:
            old.deleteLater()
        self.navigate("results" if self.state.session is not None else "home")
        self._mode()
        # Start with focus on the window itself: no control shows a focus ring until Tab is pressed (T17).
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus(Qt.OtherFocusReason)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_header()

    def _fit_header(self) -> None:
        if not hasattr(self, "header_layout"):
            return
        layout = self.header_layout
        margins = layout.contentsMargins()
        available = self.width() - margins.left() - margins.right()
        brand, nav, utility = (row.layout().minimumSize().width() for row in self.header_rows)
        if available >= brand + nav + utility + 2 * layout.spacing():
            mode = ((0, 0, 1, 1), (0, 1, 1, 1), (0, 2, 1, 1))
        elif available >= brand + utility + layout.spacing():
            mode = ((0, 0, 1, 1), (1, 0, 1, 3), (0, 1, 1, 2))
        else:
            mode = ((0, 0, 1, 3), (2, 0, 1, 3), (1, 0, 1, 3))
        if mode != self.header_mode:
            for row, position in zip(self.header_rows, mode):
                layout.removeWidget(row)
                layout.addWidget(row, *position)
            self.header_mode = mode

    def navigate(self, key: str) -> None:
        key = key.lower()
        if key not in self.pages:
            key = {"overview": "results", "replay": "trip", "ai & anomalies": "results"}.get(key, "home")
        self.stack.setCurrentWidget(self.pages[key])
        self.nav_buttons[key].setChecked(True)

    def current(self) -> str:
        return next(k for k, p in self.pages.items() if p is self.stack.currentWidget())

    # ---- colour mode (T16) ------------------------------------------------------
    def _apply_theme(self, scheme=None) -> None:
        mode = theme.resolve_mode(self.state.appearance, scheme)
        theme.apply(mode)
        app = QApplication.instance()
        hints = app.styleHints()
        if hasattr(hints, "setColorScheme"):           # native title bars and dialogs follow the choice
            if self.state.appearance == "system":
                hints.unsetColorScheme()
            else:
                hints.setColorScheme(Qt.ColorScheme.Dark if mode == "dark" else Qt.ColorScheme.Light)
        app.setStyleSheet(theme.QSS)
        theme.configure_pyqtgraph()

    def _rebuild(self) -> None:
        cur = self.current()
        self.build()
        self.navigate(cur)

    def _apply_appearance(self) -> None:
        self._apply_theme()
        self._rebuild()

    def _system_scheme_changed(self, scheme) -> None:
        """The operating system switched light/dark: follow it only when the choice is 'system'."""
        if self.state.appearance != "system" or theme.resolve_mode("system", scheme) == theme.MODE:
            return
        self._apply_theme(scheme)
        self._rebuild()

    def toggle_lang(self) -> None:
        self.state.lang = "en" if self.state.lang == "ar" else "ar"
        self.state.repo.set_setting("language", self.state.lang)
        cur = self.current()
        self.build()
        self.navigate(cur)

    # ---- dialogs ----------------------------------------------------------------
    def _dialog(self, title: str, widget: QWidget, w: int = 1100, h: int = 760) -> QDialog:
        d = QDialog(self)
        d.setAttribute(Qt.WA_DeleteOnClose)       # its pages must stop listening to state
        d.setWindowTitle(title)
        screen = self.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = min(w, avail.width() - 24)
            h = min(h, avail.height() - 48)
        d.resize(w, h)
        if screen is not None:
            geo = d.frameGeometry()
            geo.moveCenter(avail.center())
            d.move(max(avail.left() + 8, geo.left()), max(avail.top() + 8, geo.top()))
        lay = QVBoxLayout(d)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(widget, 1)
        row = QHBoxLayout()                       # T17: every page dialog closes by button and by Escape
        row.addStretch()
        row.addWidget(button(tr("close"), "", d.reject))
        lay.addLayout(row)
        return d

    def open_settings(self) -> None:
        self._dialog(tr("settings"), SettingsPage(self.state), 820, 760).exec()

    def open_coding(self) -> None:
        from app.pages.personal_coding import AccessDialog, CodingPage
        gate = AccessDialog(self)
        try:
            if gate.exec() == QDialog.Accepted:
                self._dialog(self.coding_button.text(), CodingPage(self.state), 1080, 760).exec()
        finally:
            gate.deleteLater()

    def open_mechanic(self) -> None:
        from app.pages.mechanic_page import MechanicPage
        self._dialog(pick("اسأل الميكانيكي", "Ask the mechanic"), MechanicPage(self.state), 900, 760).exec()

    def open_tech(self) -> None:
        self._dialog(tr("tech_details"), AIPage(self.state)).exec()

    def open_advanced_import(self) -> None:
        self._dialog(tr("advanced_import"), ImportPage(self.state), 1200, 820).exec()

    def open_cars(self) -> None:
        from app.pages.cars_dialog import CarsDialog
        d = CarsDialog(self.state, self)
        d.setAttribute(Qt.WA_DeleteOnClose)
        d.exec()
        self.state.history_changed.emit()      # refresh the car card + trip list

    def open_live(self) -> None:
        d = LiveDialog(self.state, self)
        d.setAttribute(Qt.WA_DeleteOnClose)
        d.exec()

    # ---- status -------------------------------------------------------------------
    def _busy(self, on: bool, msg: str) -> None:
        text = tr(msg) if msg in ("loading", "analysing") else msg
        if msg.startswith("done:"):
            n = int(msg[5:])
            text = (pick("اتحللت الرحلة: مفيش ملاحظات", "Trip analysed: no findings") if n == 0 else   # not "0 ملاحظات"
                    pick(f"اتحللت الرحلة: {count_ar(n, 'ملاحظة', 'ملاحظتين', 'ملاحظات', 'ملاحظة')}",
                         f"Trip analysed: {n} finding{'' if n == 1 else 's'}"))
        self.statusBar().showMessage(text, 0 if on else 6000)

    def _mode(self) -> None:
        s = self.state.session
        if not hasattr(self, "mode_pill"):
            return
        if s is None:
            self.mode_pill.hide()
            self._fit_header()
            return
        self.mode_pill.show()
        o = s.meta.origin.value
        fg, bg = theme.ORIGIN_PILLS[o]          # tinted pills that read on the graphite header
        self.mode_pill.set(tr("origin_" + o), fg, bg)
        self._fit_header()
