"""T17 follow-up: the file-quality warnings are stored in English (the record) and shown in the interface
language. The inputs are the warnings build_quality_report itself writes."""
import re

import numpy as np
import pandas as pd
import pytest

from ai.explain import quality_warning
from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
from core.validation.quality import build_quality_report


def _warnings():
    t = np.r_[np.arange(20.0), np.arange(40.0, 60.0)]                    # one 21 s gap
    t[5] = 3.0                                                           # time goes back once
    rpm = np.full(len(t), 900.0)
    rpm[:10] = np.nan                                                    # 25% missing
    data = pd.DataFrame({"t_s": t, "rpm": rpm, "coolant_temp_c": np.nan})
    session = NormalizedSession(data, SessionMetadata("f.csv", DataOrigin.RECORDED, TimeBasis.SYNTHETIC_CLOCK,
                                                      unit_conversions={"coolant_temp_c": "F->C"}))
    return build_quality_report(session, len(data), {"rpm": 2}, {"rpm": 3}, 1, []).warnings


def test_every_warning_the_report_writes_has_an_arabic_wording():
    warnings = _warnings()
    assert len(warnings) >= 6                                            # the inputs really exercise the report
    for w in warnings:
        ar = quality_warning(w, "ar")
        assert ar != w, w
        assert not re.search(r"\b(values|missing|time|gaps|rows|mapped|verify|replay)\b", ar), ar


def test_english_stays_as_recorded_and_signals_get_their_names():
    w = "rpm: 25% of values missing."
    assert quality_warning(w, "en") == w
    from app.widgets.common import signal_label
    assert quality_warning(w, "ar", signal_label) == "لفات المحرك: 25% من القيم ناقصة."   # as the screen names it
    assert quality_warning(w, "ar").startswith("سرعة دوران المحرك")                     # the report's name


def test_an_unknown_warning_is_shown_as_it_is():
    assert quality_warning("Something new the report learned to say.", "ar") == "Something new the report learned to say."


@pytest.mark.parametrize("error", ["[ERROR] No numeric vehicle signal could be mapped."])
def test_the_blocking_error_is_translated_too(error):
    assert quality_warning(error, "ar").startswith("[خطأ]")


# ---- the reason after "Import failed:" ----------------------------------------------------------------
def _error_for(path):
    from core.data_sources.base import DataSourceError
    from core.data_sources.files import RecordedFileSource
    try:
        _ = RecordedFileSource(path).raw                                 # reading the file raises
    except DataSourceError as e:
        return f"DataSourceError: {e}"                                  # as the worker reports it
    raise AssertionError("no error")


@pytest.mark.parametrize(("name", "content", "starts"), [
    ("missing.csv", None, "الملف مش موجود"),
    ("empty.csv", b"", "الملف فاضي"),
    ("notes.pdf", b"%PDF-1.4", "نوع الملف"),
    ("broken.xlsx", b"not a spreadsheet", "تعذّر قراءة broken.xlsx"),
    ("header.csv", b"t_s,rpm\n", "header.csv مفيهوش صفوف بيانات"),
])
def test_an_import_error_reads_in_arabic_and_keeps_its_detail(tmp_path, name, content, starts):
    from ai.explain import import_error
    path = tmp_path / name
    if content is not None:
        path.write_bytes(content)
    message = _error_for(path)
    ar = import_error(message, "ar")
    assert ar.startswith(starts), ar
    assert "DataSourceError" not in ar
    assert import_error(message, "en") == message.removeprefix("DataSourceError: ")


@pytest.mark.parametrize(("language", "expected"), [
    ("ar", "الملف مش موجود: missing-review.csv"), ("en", "File not found: missing-review.csv")])
def test_a_failed_import_from_home_is_reported_in_the_interface_language(qapp, tmp_path, language, expected):  # REV-034
    from app.i18n import lang, set_lang
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository
    previous = lang()
    set_lang(language)
    try:
        state = AppState(Repository(connect(tmp_path / "e.sqlite3")))
        shown = []
        state.error.connect(shown.append)
        state._load_failed("DataSourceError: File not found: missing-review.csv")      # as the worker reports it
        assert shown == [expected]                                       # the file name and the reason kept
    finally:
        set_lang(previous)
