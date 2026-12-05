"""Reusable widgets for the light UI."""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import theme
from app.i18n import pick, tr
from core.schema import CANONICAL_FIELDS


def fit_to_screen(window: QWidget, width: int, height: int) -> None:
    """Resize to (width, height) but never past the usable screen area at the current Windows scaling: a
    1366x768 laptop at 125 % offers about 1093x614, less than most dialogs' preferred size."""
    from PySide6.QtGui import QGuiApplication
    screen = window.screen() or QGuiApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        width, height = min(width, avail.width() - 24), min(height, avail.height() - 48)
    window.resize(max(320, width), max(240, height))


def local_timestamp(value: str) -> str:
    """Display an ISO timestamp in the computer's timezone. SQLite stores naive UTC."""
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        text = stamp.astimezone().strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError, OverflowError):
        return tr("na")
    return pick(f"\u200e{text}", text)


def trip_duration(row) -> str:
    """Nearest minute with Arabic number agreement; a trip under a minute says so instead of '0'. A file without
    time has only a playback clock, so its real length is unknown (REV-022). Used by Home and My cars."""
    from ai.explain import count_ar
    if row.time_basis == "synthetic_clock":
        return pick("غير معروفة (الملف بلا توقيت)", "unknown (no time in the file)")
    seconds = row.duration_s
    if pd.isna(seconds):                                     # nothing recorded
        return pick("غير معروفة", "unknown")
    if seconds < 60:
        return pick("أقل من دقيقة", "under 1 min")
    m = round(seconds / 60)
    return pick(count_ar(m, "دقيقة", "دقيقتين", "دقائق", "دقيقة"), f"{m} min")


def message_box(parent, title: str, text: str, warning: bool = False) -> QMessageBox:
    """A message with its button in the interface language: the app loads no Qt translation, so Qt's own
    'OK', 'Yes' and 'No' would stay English in the Arabic interface (T17)."""
    box = QMessageBox(QMessageBox.Warning if warning else QMessageBox.Information, title, text, parent=parent)
    box.addButton(pick("تمام", "OK"), QMessageBox.AcceptRole)
    return box


def tell(parent, title: str, text: str, warning: bool = False) -> None:
    message_box(parent, title, text, warning).exec()


def question_box(parent, title: str, text: str, yes: str) -> tuple[QMessageBox, QPushButton]:
    """A question whose answer names the action ('Delete', not 'Yes'). Enter and Esc both pick Cancel, so a
    stray key never deletes anything."""
    box = QMessageBox(QMessageBox.Question, title, text, parent=parent)
    yes_button = box.addButton(yes, QMessageBox.AcceptRole)
    cancel = box.addButton(pick("إلغاء", "Cancel"), QMessageBox.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    return box, yes_button


def ask(parent, title: str, text: str, yes: str) -> bool:
    box, yes_button = question_box(parent, title, text, yes)
    box.exec()
    return box.clickedButton() is yes_button


def h1(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("h1")
    return lab


def h2(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("h2")
    return lab


def muted(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("muted")
    lab.setWordWrap(True)
    return lab


def wrap(text: str, size: float | None = None, bold: bool = False, color: str | None = None) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    css = []
    if size:
        css.append(f"font-size:{size}pt")
    if bold:
        css.append("font-weight:700")
    if color:
        css.append(f"color:{color}")
    if css:
        lab.setStyleSheet(";".join(css) + ";background:transparent")
    return lab


def button(text: str, kind: str = "", slot=None) -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    return b


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, shadow: bool = False, margins: int = 18):
        super().__init__(parent)
        self.setObjectName("card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(margins, margins, margins, margins)
        self.lay.setSpacing(8)
        if shadow:
            eff = QGraphicsDropShadowEffect(self)
            eff.setBlurRadius(18)
            eff.setOffset(0, 2)
            eff.setColor(theme.shadow_color())
            self.setGraphicsEffect(eff)


class Pill(QLabel):
    def __init__(self, text: str = "", fg: str | None = None, bg: str | None = None):
        super().__init__()
        self.set(text, fg or theme.MUTED, bg or theme.NEUTRAL_SOFT)      # read at build time (T16)

    def set(self, text: str, fg: str, bg: str) -> None:
        self.setText(text)
        self.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:4px; padding:3px 9px; font-weight:600;")


# Backwards-compatible name used by older widgets.
class Badge(Pill):
    def __init__(self, text: str = "", color: str | None = None):
        super().__init__(text, theme.ON_STATUS, color or theme.MUTED)

    def set(self, text: str, color: str, bg: str | None = None) -> None:  # type: ignore[override]
        if bg is not None:
            super().set(text, color, bg)
        else:
            super().set(text, theme.ON_STATUS, color)


SIGNAL_LABELS = {
    "speed_kmh": ("السرعة", "Speed"),
    "rpm": ("لفات المحرك", "Engine RPM"),
    "coolant_temp_c": ("حرارة المحرك", "Engine temp"),
    "control_module_voltage": ("فولت الـECU", "ECU voltage"),
    "scan_tool_voltage": ("فولت جهاز الفحص", "Scan-tool voltage"),
    "engine_load_pct": ("حمل المحرك", "Engine load"),
    "throttle_pct": ("البوابة", "Throttle"),
    "intake_air_temp_c": ("حرارة هوا السحب", "Intake air temp"),
    "manifold_pressure_kpa": ("ضغط السحب", "Intake pressure"),
    "fuel_level_pct": ("مستوى البنزين", "Fuel level"),
    "baro_pressure_kpa": ("الضغط الجوي", "Barometric pressure"),
    "mass_air_flow_g_per_s": ("كمية الهوا الداخلة (MAF)", "Mass air flow"),
    "ambient_air_temp_c": ("حرارة الجو", "Ambient temperature"),
    "short_fuel_trim_pct": ("تصحيح البنزين اللحظي", "Short-term fuel trim"),
    "long_fuel_trim_pct": ("تصحيح البنزين الطويل", "Long-term fuel trim"),
}


def signal_label(sig: str) -> str:
    ar, en = SIGNAL_LABELS.get(sig, (sig, sig))
    return pick(ar, en)


class ValueCard(Card):
    """Big live value for one signal; shows N/A when the signal is unavailable."""

    def __init__(self, field: str):
        super().__init__(margins=14)
        self.field = field
        self.title = muted(signal_label(field))
        self.value = QLabel(tr("na"))
        self.value.setStyleSheet("font-size:24pt; font-weight:700; background:transparent")
        self.unit = muted(CANONICAL_FIELDS[field].unit)
        row = QHBoxLayout()
        row.addWidget(self.value)
        row.addWidget(self.unit, 0, Qt.AlignBottom)
        row.addStretch()
        self.state_lbl = QLabel("")                  # the severity in words, beside its colour (T17, check 4)
        self.state_lbl.setStyleSheet("font-weight:700; background:transparent")
        self.lay.addWidget(self.title)
        self.lay.addLayout(row)
        self.lay.addWidget(self.state_lbl)
        self.setMinimumWidth(150)

    def update_value(self, v: float | None, available: bool = True, color: str | None = None,
                     severity_text: str = "") -> None:
        self.state_lbl.setText(severity_text if available else "")
        self.state_lbl.setStyleSheet(f"font-weight:700; color:{color or theme.MUTED}; background:transparent")
        if not available:
            self.value.setText(tr("na"))
            self.value.setStyleSheet(f"font-size:16pt; font-weight:600; color:{theme.MUTED}; background:transparent")
            return
        txt = "—" if v is None or v != v else (f"{v:,.1f}" if abs(v) < 100 else f"{v:,.0f}")
        self.value.setText(txt)
        self.value.setStyleSheet(f"font-size:24pt; font-weight:700; color:{color or theme.TEXT}; background:transparent")


# Kept for the technical-details widgets.
SignalCard = ValueCard


class ClickableCard(Card):
    clicked = Signal()

    def mousePressEvent(self, e):  # noqa: N802
        self.clicked.emit()
        super().mousePressEvent(e)


def fill_table(table: QTableWidget, df: pd.DataFrame, max_rows: int | None = None,
               float_fmt: str = "{:.3g}") -> None:
    table.clear()
    df = df if max_rows is None else df.head(max_rows)
    table.setRowCount(len(df))
    table.setColumnCount(len(df.columns))
    table.setHorizontalHeaderLabels([str(c) for c in df.columns])
    for i, row in enumerate(df.itertuples(index=False)):
        for j, v in enumerate(row):
            if isinstance(v, float):
                txt = "" if v != v else float_fmt.format(v)
            else:
                txt = "" if v is None else str(v)
            if txt[:1] == "-" and txt[1:2].isdigit():
                txt = "‎" + txt                   # keeps the minus in front in a right-to-left table (T17)
            item = QTableWidgetItem(txt)
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            table.setItem(i, j, item)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    table.horizontalHeader().setStretchLastSection(True)


def readonly_table() -> QTableWidget:
    t = QTableWidget()
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.verticalHeader().setVisible(False)
    t.setShowGrid(False)
    return t


def hline() -> QFrame:
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background:{theme.BORDER}")
    return f


def vbox(*widgets, spacing: int = 8) -> QVBoxLayout:
    lay = QVBoxLayout()
    lay.setSpacing(spacing)
    for w in widgets:
        if isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    return lay
