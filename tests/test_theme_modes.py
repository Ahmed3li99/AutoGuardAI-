"""T16 (tasks/T16-theme-spec-AR.md): semantic colour tokens for light and dark, saved and following the system."""
import re
from pathlib import Path

import pytest

from app import theme

HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")
ROOT = Path(__file__).resolve().parents[1]


def _channel(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _luminance(hex_colour: str) -> float:
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


TEXT_PAIRS = [("text", "bg"), ("text", "surface"), ("text", "surface_2"), ("muted", "bg"), ("muted", "surface"),
              ("muted", "surface_2"), ("link", "bg"), ("link", "surface"), ("ok", "surface"), ("attention", "surface"),
              ("warning", "surface"), ("synthetic", "surface"), ("ok", "ok_soft"), ("attention", "attention_soft"),
              ("warning", "warning_soft"), ("synthetic", "synthetic_soft"), ("muted", "neutral_soft"),
              ("text", "neutral_soft"), ("on_primary", "primary"), ("on_status", "warning"), ("on_chrome", "chrome"),
              ("on_chrome_muted", "chrome"), ("tooltip_text", "tooltip_bg")]
UI_PAIRS = [("focus", "bg"), ("focus", "surface"), ("accent", "chrome")]     # non-text: 3:1


@pytest.fixture
def light_after():
    yield
    theme.apply("light")
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is not None:
        QApplication.instance().setStyleSheet(theme.QSS)


def test_both_modes_define_the_same_valid_tokens():
    assert set(theme.LIGHT) == set(theme.DARK)
    for palette in (theme.LIGHT, theme.DARK):
        for name, value in palette.items():
            values = value if isinstance(value, list) else [value]
            assert values and all(HEX.fullmatch(v) for v in values), name


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_contrast_meets_wcag_aa(mode):
    p = theme.PALETTES[mode]
    low = [(a, b, round(contrast(p[a], p[b]), 2)) for a, b in TEXT_PAIRS if contrast(p[a], p[b]) < 4.5]
    low += [(a, b, round(contrast(p[a], p[b]), 2)) for a, b in UI_PAIRS if contrast(p[a], p[b]) < 3.0]
    assert not low


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_dark_connection_panel_stands_out_from_the_page_t17(mode):
    """T17: in dark mode the panel was 1.06:1 against the page with no edge. Its fill or its edge separates it at
    least as much as a card's border does."""
    p = theme.PALETTES[mode]
    card_edge = contrast(p["border"], p["bg"])
    assert max(contrast(p["chrome_2"], p["bg"]), contrast(p["panel_edge"], p["bg"])) >= card_edge
    assert "border: 1px solid {p['panel_edge']}" in Path(theme.__file__).read_text(encoding="utf-8")


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_stylesheet_uses_only_its_own_tokens(mode):
    p = theme.PALETTES[mode]
    allowed = {v.upper() for value in p.values() for v in (value if isinstance(value, list) else [value])}
    qss = theme.build_qss(p)
    assert {h.upper() for h in HEX.findall(qss)} <= allowed
    assert not re.search(r":\s*(white|black)\b", qss)


def test_no_colour_literals_outside_the_theme():
    files = [*sorted((ROOT / "app" / "pages").glob("*.py")), ROOT / "app" / "main_window.py",
             ROOT / "app" / "widgets" / "common.py"]
    bad = [f"{f.relative_to(ROOT)}:{i}" for f in files
           for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
           if HEX.search(line) or re.search(r"""["']white["']|QColor\(""", line)]
    assert not bad


def test_resolve_mode():
    from PySide6.QtCore import Qt
    assert theme.resolve_mode("light", Qt.ColorScheme.Dark) == "light"
    assert theme.resolve_mode("dark", Qt.ColorScheme.Light) == "dark"
    assert theme.resolve_mode("system", Qt.ColorScheme.Dark) == "dark"
    assert theme.resolve_mode("system", Qt.ColorScheme.Light) == "light"
    assert theme.resolve_mode("system", Qt.ColorScheme.Unknown) == "light"
    assert theme.resolve_mode("rubbish", Qt.ColorScheme.Dark) == "dark"           # unknown choice: follow system


def test_apply_switches_every_token_and_derived_map(light_after):
    theme.apply("dark")
    assert theme.MODE == "dark" and theme.BG == theme.DARK["bg"] and theme.TEXT == theme.DARK["text"]
    assert theme.QSS == theme.build_qss(theme.DARK)
    assert theme.LEVEL_COLORS["warning"] == (theme.DARK["warning"], theme.DARK["warning_soft"])
    assert theme.PLOT_COLORS == theme.DARK["plot"]
    theme.apply("light")
    assert theme.BG == "#F2F4F5" and theme.QSS == theme.build_qss(theme.LIGHT)       # light is today's look


def _window(tmp_path, appearance=None):
    from app.main_window import MainWindow
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    repo = Repository(connect(tmp_path / "t.sqlite3"))
    if appearance:
        repo.set_setting("appearance", appearance)
    return MainWindow(AppState(repo))


def test_saved_choice_is_applied_and_a_change_rebuilds_the_pages(tmp_path, qapp, light_after):
    win = _window(tmp_path, "dark")
    assert theme.MODE == "dark" and qapp.styleSheet() == theme.build_qss(theme.DARK)
    win.navigate("report")
    before = win.pages["report"]
    win.state.set_appearance("light")
    assert theme.MODE == "light" and qapp.styleSheet() == theme.build_qss(theme.LIGHT)
    assert win.state.repo.get_setting("appearance") == "light"
    assert win.current() == "report" and win.pages["report"] is not before
    win.close()


def test_system_choice_follows_the_system_and_an_explicit_choice_does_not(tmp_path, qapp, light_after):
    from PySide6.QtCore import Qt
    win = _window(tmp_path)                                   # default: system
    assert win.state.appearance == "system"
    win._system_scheme_changed(Qt.ColorScheme.Dark)
    assert theme.MODE == "dark"
    win.state.set_appearance("light")
    win._system_scheme_changed(Qt.ColorScheme.Dark)
    assert theme.MODE == "light"
    win.close()


def test_settings_offers_the_three_choices_and_saves_one(tmp_path, qapp, light_after):
    from app.pages.settings_page import SettingsPage
    win = _window(tmp_path)
    page = SettingsPage(win.state)
    assert [page.appearance.itemData(i) for i in range(page.appearance.count())] == ["system", "light", "dark"]
    page.appearance.setCurrentIndex(2)
    assert win.state.repo.get_setting("appearance") == "dark" and theme.MODE == "dark"
    page.close()
    win.close()
