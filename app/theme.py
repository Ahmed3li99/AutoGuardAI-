"""Shared Qt styles for the desktop inspection workspace: semantic colour tokens for light and dark (T16).

Spec: tasks/T16-theme-spec-AR.md. Every colour the interface uses is a token in LIGHT and DARK under the same
name. ``apply(mode)`` sets the module-level names the pages read at build time (BG, CARD, TEXT, ...), the
derived maps and the stylesheet. The graphite header (chrome) is dark in both modes. The PDF report keeps its
own print colours (reporting/pdf_export.py) and does not follow the screen mode.
"""
from __future__ import annotations

import pyqtgraph as pg

CHOICES = ("system", "light", "dark")

LIGHT: dict = {
    # paper
    "bg": "#F2F4F5", "surface": "#FFFFFF", "surface_2": "#F7F8F9",
    "border": "#D9DFE1", "border_strong": "#BAC3C7", "scroll_hover": "#AEB9C9",
    "text": "#121417", "muted": "#5E6168",
    # links, focus and the ice-blue accent
    "link": "#225E76", "focus": "#225E76", "accent": "#86CAE1", "accent_soft": "#E4F1F6", "accent_hover": "#AFDCEC",
    "on_accent": "#121417",
    # buttons
    "primary": "#121417", "primary_hover": "#2C3037", "primary_pressed": "#343B40", "on_primary": "#FFFFFF",
    "primary_soft": "#E8ECEE", "pressed_bg": "#DCE2E5",
    "disabled_text": "#A6B0BF", "disabled_bg": "#F1F3F7", "danger_border": "#EBC2C8",
    # status
    "ok": "#1F7A4D", "ok_soft": "#E8F3EC", "attention": "#9C5F06", "attention_soft": "#FBF3E2",   # was #A16207: 4.46:1
    "warning": "#B42318", "warning_soft": "#FCEBE9", "synthetic": "#48607D", "synthetic_soft": "#ECF0F5",
    "neutral_soft": "#EEF1F5", "none_soft": "#E8ECEE", "on_status": "#FFFFFF",
    # graphite header (dark in both modes)
    "chrome": "#121417", "chrome_2": "#1E2126", "chrome_line": "#30343B", "panel_edge": "#1E2126", "on_chrome": "#ECEAE6",
    "on_chrome_muted": "#9A9DA3", "on_chrome_strong": "#FFFFFF",
    "pill_recorded_fg": "#FFB58A", "pill_recorded_bg": "#2A1C14", "pill_synthetic_fg": "#C9B8FF",
    "pill_synthetic_bg": "#231C3A", "pill_live_fg": "#7EE2B8", "pill_live_bg": "#0F2E2A",
    "tooltip_bg": "#121417", "tooltip_text": "#FFFFFF", "shadow": "#142850",
    "plot": ["#121417", "#225E76", "#0E7C86", "#B42318", "#48607D", "#9C5F06", "#1F7A4D", "#5E6168"],
}

DARK: dict = {
    "bg": "#14171A", "surface": "#1C2024", "surface_2": "#23282D",
    "border": "#343A41", "border_strong": "#4A535C", "scroll_hover": "#5C6670",
    "text": "#E8EAEC", "muted": "#A7AEB5",
    "link": "#8FD0E8", "focus": "#8FD0E8", "accent": "#86CAE1", "accent_soft": "#1D3540", "accent_hover": "#AFDCEC",
    "on_accent": "#121417",
    "primary": "#E8EAEC", "primary_hover": "#C8CDD1", "primary_pressed": "#B5BBC0", "on_primary": "#14171A",
    "primary_soft": "#2A3036", "pressed_bg": "#323941",
    "disabled_text": "#6E767E", "disabled_bg": "#20252A", "danger_border": "#6B2E2A",
    "ok": "#5DC28F", "ok_soft": "#15301F", "attention": "#E3A93F", "attention_soft": "#33270E",
    "warning": "#F28B80", "warning_soft": "#3B1D1A", "synthetic": "#A3B8D8", "synthetic_soft": "#222A3A",
    "neutral_soft": "#2A3036", "none_soft": "#2A3036", "on_status": "#14171A",
    "chrome": "#0B0D0F", "chrome_2": "#1A1D21", "chrome_line": "#2E3238", "panel_edge": "#343A41", "on_chrome": "#ECEAE6",
    "on_chrome_muted": "#A0A3A9", "on_chrome_strong": "#FFFFFF",
    "pill_recorded_fg": "#FFB58A", "pill_recorded_bg": "#2A1C14", "pill_synthetic_fg": "#C9B8FF",
    "pill_synthetic_bg": "#231C3A", "pill_live_fg": "#7EE2B8", "pill_live_bg": "#0F2E2A",
    "tooltip_bg": "#E8EAEC", "tooltip_text": "#14171A", "shadow": "#000000",
    "plot": ["#E8EAEC", "#8FD0E8", "#4FC3C9", "#F28B80", "#A3B8D8", "#E3A93F", "#5DC28F", "#A7AEB5"],
}

PALETTES = {"light": LIGHT, "dark": DARK}
MODE, PALETTE = "light", LIGHT          # set again by apply()
SHADOW_ALPHA = {"light": 22, "dark": 90}

FONT_UI = "IBM Plex Sans Arabic"
FONT_BRAND = "Archivo"
FONT_MONO = "IBM Plex Mono"


def _arrow_path() -> str:
    from core.paths import resource_root
    return (resource_root() / "app" / "assets" / "chevron_down.svg").as_posix()


def _arrow_up_path() -> str:
    from core.paths import resource_root
    return (resource_root() / "app" / "assets" / "chevron_up.svg").as_posix()


def _check_path() -> str:
    # dark mark on the accent fill; accent and on_accent are the same in both modes
    from core.paths import resource_root
    return (resource_root() / "app" / "assets" / "check.svg").as_posix()


def build_qss(p: dict) -> str:
    """The application stylesheet from one palette; every colour in it is a token of that palette."""
    return f"""
* {{ font-family: '{FONT_UI}', 'Segoe UI', 'Tahoma'; }}
QWidget {{ background: {p['bg']}; color: {p['text']}; font-size: 10.5pt; }}
QDialog {{ background: {p['bg']}; }}
QFrame#card {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 6px; }}
QFrame#card QLabel, QFrame#card QCheckBox {{ background: transparent; }}
QWidget#cardRow {{ background: transparent; }}

/* ---- graphite header ---- */
QFrame#header {{ background: {p['chrome']}; border: none; }}
QWidget#headerRow {{ background: transparent; }}
QFrame#header QLabel {{ background: transparent; color: {p['on_chrome']}; }}
QLabel#brand {{ font-family: '{FONT_BRAND}'; font-size: 15pt; font-weight: 800; color: {p['on_chrome_strong']};
               letter-spacing: 1.5px; }}
QPushButton#nav {{ background: transparent; border: none; border-radius: 0; padding: 18px 16px 15px 16px;
                   font-size: 11pt; font-weight: 600; color: {p['on_chrome_muted']};
                   border-bottom: 3px solid transparent; }}
QPushButton#nav:hover {{ color: {p['on_chrome_strong']}; }}
QPushButton#nav:checked {{ color: {p['on_chrome_strong']}; border-bottom: 3px solid {p['accent']}; }}
QPushButton#onNavy {{ background: transparent; border: 1px solid {p['chrome_line']}; border-radius: 6px;
                      padding: 7px 14px; color: {p['on_chrome']}; }}
QPushButton#onNavy:hover {{ background: {p['chrome_2']}; border-color: {p['on_chrome_muted']};
                            color: {p['on_chrome_strong']}; }}

QLabel#h1 {{ font-size: 21pt; font-weight: 700; color: {p['text']}; }}
QLabel#h2 {{ font-size: 13pt; font-weight: 700; color: {p['text']}; }}
QLabel#muted {{ color: {p['muted']}; }}
QTextEdit#reportStatus {{ background: transparent; border: none; color: {p['muted']}; padding: 0; }}
QLabel#eyebrow {{ color: {p['link']}; font-size: 9pt; font-weight: 700; letter-spacing: 1px; }}

QPushButton {{ background: {p['surface']}; border: 1px solid {p['border_strong']}; border-radius: 6px;
               padding: 8px 16px; color: {p['text']}; font-weight: 600; }}
QPushButton:hover {{ border-color: {p['primary']}; color: {p['primary']}; background: {p['primary_soft']}; }}
QPushButton:pressed {{ background: {p['pressed_bg']}; }}
QPushButton:disabled {{ color: {p['disabled_text']}; background: {p['disabled_bg']}; border-color: {p['border']}; }}
QPushButton#primary {{ background: {p['primary']}; border: 1px solid {p['primary']}; color: {p['on_primary']}; }}
QPushButton#primary:hover {{ background: {p['primary_hover']}; border-color: {p['primary_hover']};
                              color: {p['on_primary']}; }}
QPushButton#primary:pressed {{ background: {p['primary_pressed']}; }}
QPushButton#primary:disabled {{ background: {p['disabled_bg']}; border-color: {p['border']};
                                color: {p['disabled_text']}; }}   /* T17: a dark grey looked active */
QPushButton#danger {{ color: {p['warning']}; border-color: {p['danger_border']}; }}
QPushButton#danger:disabled {{ color: {p['disabled_text']}; background: {p['disabled_bg']};
                               border-color: {p['border']}; }}
QPushButton#danger:hover {{ background: {p['warning_soft']}; border-color: {p['warning']}; color: {p['warning']}; }}
QPushButton#link {{ background: transparent; border: none; color: {p['link']}; padding: 4px; text-align: left;
                    font-weight: 600; }}
QPushButton#link:hover {{ text-decoration: underline; background: transparent; }}

QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{ background: {p['surface']}; border: 1px solid {p['border_strong']};
    border-radius: 6px; padding: 7px 10px; }}
QComboBox:hover, QLineEdit:focus, QSpinBox:focus {{ border-color: {p['accent']}; }}
QComboBox::drop-down {{ border: none; width: 26px; subcontrol-origin: padding; }}
QComboBox::down-arrow {{ image: url({_arrow_path()}); width: 12px; height: 12px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; width: 22px; border: none; background: transparent; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({_arrow_up_path()}); width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({_arrow_path()}); width: 10px; height: 10px; }}
QComboBox QAbstractItemView {{ background: {p['surface']}; border: 1px solid {p['border']};
    selection-background-color: {p['primary_soft']}; selection-color: {p['text']}; outline: none; }}
QTableWidget, QTableView, QTextEdit, QPlainTextEdit, QListWidget {{ background: {p['surface']};
    border: 1px solid {p['border']}; border-radius: 6px; gridline-color: {p['border']};
    selection-background-color: {p['primary_soft']}; selection-color: {p['text']};
    alternate-background-color: {p['surface_2']}; }}
QHeaderView::section {{ background: {p['surface_2']}; color: {p['muted']}; border: none;
    border-bottom: 1px solid {p['border']}; padding: 8px 6px; font-weight: 700; font-size: 9.5pt; }}
QScrollArea {{ border: none; background: {p['bg']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p['border_strong']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {p['scroll_hover']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p['border_strong']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QSlider::groove:horizontal {{ height: 6px; background: {p['border']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {p['accent']}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {p['surface']}; border: 2px solid {p['accent']}; width: 14px; margin: -6px 0;
                              border-radius: 9px; }}
QProgressBar {{ background: {p['border']}; border: none; border-radius: 6px; height: 12px; text-align: center;
    color: {p['text']}; font-weight: 600; }}
QProgressBar::chunk {{ background: {p['accent']}; border-radius: 6px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {p['border_strong']}; border-radius: 4px;
                        background: {p['surface']}; }}
QCheckBox::indicator:hover {{ border-color: {p['focus']}; }}
QCheckBox::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; image: url({_check_path()}); }}
QCheckBox::indicator:disabled {{ background: {p['disabled_bg']}; border-color: {p['border']}; }}
QCheckBox::indicator:checked:disabled {{ background: {p['border_strong']}; border-color: {p['border_strong']}; }}
QGroupBox {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 6px; margin-top: 16px;
             padding: 12px; font-weight: 600; }}
QGroupBox QLabel {{ background: transparent; }}   /* T17: no grey box behind labels in a group */
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; right: 12px; padding: 0 4px; color: {p['muted']}; }}
QTabWidget::pane {{ border: 1px solid {p['border']}; border-radius: 6px; background: {p['surface']}; }}
QTabBar::tab {{ background: transparent; padding: 8px 14px; color: {p['muted']}; font-weight: 600; }}
QTabBar::tab:selected {{ color: {p['text']}; border-bottom: 2px solid {p['accent']}; }}
QStatusBar {{ background: {p['surface']}; color: {p['muted']}; border-top: 1px solid {p['border']}; }}
QFrame#connectPanel {{ background: {p['chrome_2']}; border: 1px solid {p['panel_edge']}; border-radius: 6px; }}
QFrame#connectPanel QLabel {{ background: transparent; color: {p['on_chrome']}; }}
QFrame#connectPanel QLabel#h2 {{ font-size: 18pt; color: {p['on_chrome_strong']}; }}
QPushButton#connectAction {{ background: {p['accent']}; border: 1px solid {p['accent']}; color: {p['on_accent']}; }}
QPushButton#connectAction:hover {{ background: {p['accent_hover']}; }}
QPushButton:focus, QComboBox:focus {{ border: 2px solid {p['focus']}; }}
QPushButton#nav:focus, QPushButton#onNavy:focus, QPushButton#connectAction:focus {{ border: 2px solid {p['accent']}; }}
QToolTip {{ background: {p['tooltip_bg']}; color: {p['tooltip_text']}; border: none; padding: 6px 8px; }}
"""


def resolve_mode(choice: str, scheme=None) -> str:
    """'light' or 'dark' for a saved choice. 'system' (and any unknown value) follows the operating system's
    colour scheme; an unknown system scheme means light."""
    if choice in ("light", "dark"):
        return choice
    if scheme is None:
        from PySide6.QtGui import QGuiApplication
        app = QGuiApplication.instance()
        scheme = app.styleHints().colorScheme() if app is not None else None
    from PySide6.QtCore import Qt
    return "dark" if scheme == Qt.ColorScheme.Dark else "light"


def apply(mode: str) -> None:
    """Make ``mode`` current: the module-level colour names, the derived maps and QSS."""
    mode = mode if mode in PALETTES else "light"
    p = PALETTES[mode]
    g = globals()
    g["MODE"], g["PALETTE"] = mode, p
    for name, value in p.items():
        if name != "plot":
            g[name.upper()] = value
    # names the pages already use
    g.update(BG=p["bg"], CARD=p["surface"], ACCENT_TEXT=p["link"], PRIMARY_DARK=p["primary_hover"],
             INK=p["chrome"], INK_2=p["chrome_2"], INK_LINE=p["chrome_line"], ON_INK=p["on_chrome"],
             ON_INK_MUTED=p["on_chrome_muted"])
    g.update(NAVY=p["chrome"], NAVY_2=p["chrome_2"], NAVY_LINE=p["chrome_line"], ON_NAVY=p["on_chrome"],
             ON_NAVY_MUTED=p["on_chrome_muted"])
    g["ORIGIN_COLORS"] = {"recorded": p["primary"], "synthetic": p["synthetic"], "live_obd": p["ok"]}
    g["ORIGIN_PILLS"] = {"recorded": (p["pill_recorded_fg"], p["pill_recorded_bg"]),
                         "synthetic": (p["pill_synthetic_fg"], p["pill_synthetic_bg"]),
                         "live_obd": (p["pill_live_fg"], p["pill_live_bg"])}
    g["SEVERITY_COLORS"] = {"attention": p["attention"], "warning": p["warning"]}
    g["LEVEL_COLORS"] = {"ok": (p["ok"], p["ok_soft"]), "attention": (p["attention"], p["attention_soft"]),
                         "warning": (p["warning"], p["warning_soft"]), "none": (p["muted"], p["none_soft"])}
    g["STATUS_COLORS"] = {"Normal": p["ok"], "Attention": p["attention"], "Warning": p["warning"]}
    g["PLOT_COLORS"] = list(p["plot"])
    g["QSS"] = build_qss(p)


def shadow_color():
    """The card shadow for the current mode."""
    from PySide6.QtGui import QColor
    c = QColor(PALETTE["shadow"])
    c.setAlpha(SHADOW_ALPHA[MODE])
    return c


apply("light")


def load_fonts() -> list[str]:
    """Register the bundled open-licensed fonts (app/assets/fonts, OFL). Needs a Qt application.
    Missing files are skipped: the stylesheet then falls back to Segoe UI."""
    from PySide6.QtGui import QFontDatabase

    from core.paths import resource_root
    families = []
    for f in sorted((resource_root() / "app" / "assets" / "fonts").glob("*.ttf")):
        i = QFontDatabase.addApplicationFont(str(f))
        families += QFontDatabase.applicationFontFamilies(i) if i >= 0 else []
    return sorted(set(families))


def configure_pyqtgraph() -> None:
    pg.setConfigOptions(antialias=True, background=PALETTE["surface"], foreground=PALETTE["muted"])
