"""Real-widget tests for app/icons.py, via pytest-qt's qtbot (a live QApplication).

Why this file exists: the suite asserts on the data a widget reads, not on the widget.
These render actual pixmaps and an actual QLabel, so a silently broken QtSvg plugin, a
missing bundled logo, or a wrong device-pixel-ratio fails here instead of shipping.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtGui import QIcon

from app import icons


def _opaque_pixel_count(pm) -> int:
    """How many pixels the renderer actually painted (alpha > 0)."""
    img = pm.toImage()
    return sum(
        1
        for y in range(img.height())
        for x in range(img.width())
        if img.pixelColor(x, y).alpha() > 0
    )


def test_pixmap_renders_the_svg_at_the_requested_device_ratio(qtbot):
    pm = icons.pixmap("home", "#111111", size=20, ratio=2.0)
    assert not pm.isNull()
    assert (pm.width(), pm.height()) == (40, 40)        # size * ratio
    assert pm.devicePixelRatio() == pytest.approx(2.0)  # stays crisp on a HiDPI screen
    # The strokes were actually painted: a broken QtSvg plugin returns a blank image
    # of exactly the right size, which a size-only assertion would pass.
    assert _opaque_pixel_count(pm) > 0


def test_every_named_icon_paints_something(qtbot):
    blank = [n for n in icons.PATHS if _opaque_pixel_count(icons.pixmap(n, "#111111", size=20)) == 0]
    assert blank == []


def test_padding_widens_the_pixmap_without_changing_its_height(qtbot):
    pm = icons.pixmap("trash", "#111111", size=20)
    padded = icons._padded(pm, 20, 6)
    assert (padded.width(), padded.height()) == (64, 40)  # (20 + 2*6) * 2, 20 * 2
    assert padded.devicePixelRatio() == pytest.approx(2.0)


def test_icon_carries_both_checked_and_unchecked_pixmaps(qtbot):
    ic = icons.icon("gauge", "#111111", checked_color="#ffffff", size=20, pad=6)
    off = ic.pixmap(20, 20, QIcon.Normal, QIcon.Off)
    on = ic.pixmap(20, 20, QIcon.Normal, QIcon.On)
    assert not off.isNull() and not on.isNull()
    assert _opaque_pixel_count(off) > 0 and _opaque_pixel_count(on) > 0


def test_tile_is_a_shown_label_holding_the_icon(qtbot):
    lab = icons.tile("shield", "#ffffff", "#204060", size=44)
    qtbot.addWidget(lab)
    lab.show()
    qtbot.waitExposed(lab)
    assert lab.isVisible()
    assert (lab.width(), lab.height()) == (44, 44)
    assert not lab.pixmap().isNull()
    assert _opaque_pixel_count(lab.pixmap()) > 0


def test_app_icon_finds_the_bundled_logo_files(qtbot):
    ic = icons.app_icon()
    assert not ic.isNull(), "logo PNGs not found under resource_root() - packaging would ship no icon"
    assert ic.availableSizes(), "QIcon loaded no file"
