"""T17: every character the interface can show exists in the bundled UI font (no empty boxes).

The T15 inventory found symbols such as the record dot and the disclosure arrows drawn as empty boxes,
because IBM Plex Sans Arabic has no glyph for them. This test reads every string constant in the
interface code and the text producers it shows, and checks each non-ASCII character against that font."""
import ast
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [*sorted((ROOT / "app").rglob("*.py")), ROOT / "ai" / "explain.py", ROOT / "ai" / "case_result.py"]


def _strings(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {id(n.body[0].value) for n in ast.walk(tree)
                  if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
                  and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            yield node.lineno, node.value


def test_every_interface_character_has_a_glyph_in_the_ui_font(qapp):
    pytest.importorskip("PySide6")
    from PySide6.QtGui import QFont, QFontMetrics

    from app.theme import FONT_UI, load_fonts
    assert FONT_UI in load_fonts()
    fm = QFontMetrics(QFont(FONT_UI))
    missing = sorted({f"{p.relative_to(ROOT)}:{line} U+{ord(ch):04X}"
                      for p in SOURCES for line, text in _strings(p)
                      for ch in text if ord(ch) > 0x7F and unicodedata.category(ch) != "Cf"
                      and not fm.inFontUcs4(ord(ch))})       # Cf: invisible marks such as U+200E, never drawn
    assert not missing
