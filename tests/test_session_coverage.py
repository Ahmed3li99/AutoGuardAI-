"""T8: a coverage record per session — for every reading, what was requested, answered, empty, failed,
unsupported or simply not in the source (rule R03: no reply is not "no module" and not a fault)."""
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from core.data_sources.obd_optional import READ_ONLY_PIDS, OBDDataSource
from database.connection import connect
from database.repositories import Repository


class _Resp:
    def __init__(self, value):
        self.value = value

    def is_null(self):
        return self.value is None


class _Conn:
    """RPM answers, SPEED answers empty, COOLANT_TEMP raises, everything else is unsupported."""
    supported = {"RPM", "SPEED", "COOLANT_TEMP", "VIN"}

    def is_connected(self):
        return True

    def supports(self, command):
        return command.name in self.supported

    def query(self, command):
        if command.name == "RPM":
            return _Resp(850.0)
        if command.name == "SPEED":
            return _Resp(None)
        if command.name == "COOLANT_TEMP":
            raise TimeoutError("no reply")
        if command.name == "VIN":
            return _Resp(None)
        return _Resp(None)

    def close(self):
        pass


def _live_session(polls=3):
    conn = _Conn()
    names = [*READ_ONLY_PIDS, "GET_DTC", "GET_CURRENT_DTC", "STATUS", "VIN"]
    obd = SimpleNamespace(commands=SimpleNamespace(**{n: SimpleNamespace(name=n) for n in names}),
                          OBD=lambda *a, **kw: conn)
    clock = iter(float(i) for i in range(100)).__next__
    source = OBDDataSource("COM5", enabled=True, obd_module=obd, clock=clock)
    source.open()
    source.identify()
    for _ in range(polls):
        source.poll_once()
    return source.read_session()


def test_live_session_records_each_reading_status_and_counts():
    cov = _live_session().meta.coverage
    assert cov["version"] == "coverage-v1" and cov["source_kind"] == "live_obd"
    rpm, speed, coolant = (cov["signals"][k] for k in ("rpm", "speed_kmh", "coolant_temp_c"))
    assert rpm == {"status": "measured", "source": "PID RPM", "requested": 3, "answered": 3, "empty": 0, "failed": 0}
    assert speed["status"] == "no_valid_data" and speed["empty"] == 3 and speed["answered"] == 0
    assert coolant["status"] == "failed" and coolant["failed"] == 3
    assert cov["signals"]["throttle_pct"]["status"] == "unsupported"
    assert cov["signals"]["throttle_pct"]["requested"] == 0
    assert cov["checks"]["vin"] == "not_reported"


def test_distance_counters_join_the_coverage_record_in_its_words_t8b(tmp_path):
    """T8b: each counter's status is in the coverage record next to the readings, survives save and reopen, and
    shows in the summary. A counter that did not answer is not "measured"; the reader's own word is kept."""
    from ai.explain import coverage_summary

    conn = _Conn()
    names = [*READ_ONLY_PIDS, "GET_DTC", "GET_CURRENT_DTC", "STATUS", "VIN"]
    obd = SimpleNamespace(commands=SimpleNamespace(**{n: SimpleNamespace(name=n) for n in names}),
                          OBD=lambda *a, **kw: conn)
    source = OBDDataSource("COM5", enabled=True, obd_module=obd, clock=iter(float(i) for i in range(100)).__next__)
    source.open()
    source.poll_once()
    source.vehicle_counters = {
        "odometer_km": {"status": "ok", "value": 81234.5},
        "distance_since_codes_cleared_km": {"status": "no_reply", "value": None},
        "distance_with_mil_on_km": {"status": "unsupported", "value": None},
        "engine_oil_level": {"status": "not_standard", "value": None},
        "engine_oil_life": {"status": "something_new", "value": None},
    }
    session = source.read_session()
    counters = session.meta.coverage["counters"]
    assert counters["odometer_km"] == {"status": "measured", "reader_status": "ok", "source": "PID A6"}
    assert counters["distance_since_codes_cleared_km"]["status"] == "no_valid_data"
    assert counters["distance_since_codes_cleared_km"]["source"] == "PID 31"
    assert counters["distance_with_mil_on_km"] == {"status": "unsupported", "reader_status": "unsupported",
                                                   "source": "PID 21"}
    assert counters["engine_oil_level"]["status"] == "not_standard" and counters["engine_oil_level"]["source"] is None
    assert counters["engine_oil_life"]["status"] == "something_new"          # unknown: kept, never guessed
    repo = Repository(connect(tmp_path / "c.sqlite3"))
    loaded, _ = repo.load_session(repo.save_session(session))
    assert loaded.meta.coverage["counters"] == counters
    line = coverage_summary(loaded, "ar")
    assert "odometer_km" in line.split("اتقرت:")[1].splitlines()[0]
    assert "distance_with_mil_on_km" in line and "محتاجة مرجع الشركة: engine_oil_level" in line
    assert "Needs the maker's reference: engine_oil_level" in coverage_summary(loaded, "en")


def test_coverage_survives_save_and_reopen(tmp_path):
    session = _live_session()
    repo = Repository(connect(tmp_path / "c.sqlite3"))
    loaded, _ = repo.load_session(repo.save_session(session))
    assert loaded.meta.coverage == session.meta.coverage


def test_file_import_distinguishes_absent_columns_from_empty_ones(tmp_path):
    from core.data_sources.files import RecordedFileSource
    path = tmp_path / "trip.csv"
    pd.DataFrame({"t_s": [0.0, 1.0, 2.0], "rpm": [800, 810, 805], "speed_kmh": [np.nan] * 3}).to_csv(path, index=False)
    cov = RecordedFileSource(path).read_session().meta.coverage
    assert cov["source_kind"] == "file"
    assert cov["signals"]["rpm"]["status"] == "measured" and cov["signals"]["rpm"]["source"] == "column rpm"
    assert cov["signals"]["speed_kmh"]["status"] == "no_valid_data"
    assert cov["signals"]["coolant_temp_c"]["status"] == "not_in_source"
    assert cov["signals"]["rpm"]["requested"] is None                  # a file has no request counts


def test_old_session_without_a_record_is_not_guessed(tmp_path):
    from ai.explain import coverage_summary
    session = _live_session()
    repo = Repository(connect(tmp_path / "old.sqlite3"))
    sid = repo.save_session(session)
    meta = json.loads(repo.conn.execute("SELECT meta_json FROM sessions WHERE id=?", (sid,)).fetchone()[0])
    meta.pop("coverage")
    with repo.conn:
        repo.conn.execute("UPDATE sessions SET meta_json=? WHERE id=?", (json.dumps(meta), sid))
    loaded, _ = repo.load_session(sid)
    assert loaded.meta.coverage is None
    assert "not recorded" in coverage_summary(loaded, "en")


def test_summary_names_measured_failed_and_unsupported_readings():
    from ai.explain import coverage_summary
    text = coverage_summary(_live_session(), "en")
    assert "Measured" in text and "rpm" in text.lower()
    assert "failed" in text.lower() and "coolant" in text.lower()
    assert "unsupported" in text.lower()
    ar = coverage_summary(_live_session(), "ar")
    assert "اتقرت" in ar or "مقاسة" in ar


def test_results_screen_shows_the_coverage_line(tmp_path, qapp):
    import sklearn  # noqa: F401 - load scientific stack before Qt's import hook
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QLabel

    from app.i18n import lang, set_lang
    from app.pages.results_page import ResultsPage
    from app.state import AppState
    repo = Repository(connect(tmp_path / "screen.sqlite3"))
    sid = repo.save_session(_live_session())
    loaded, quality = repo.load_session(sid)
    state = AppState(repo)
    state.set_session(loaded, quality, sid)
    previous = lang()
    try:
        set_lang("en")
        page = ResultsPage(state, lambda: None)
        qapp.processEvents()
        texts = [label.text() for label in page.findChildren(QLabel)]
        assert "Reading coverage" in texts
        assert any("Request failed: coolant_temp_c" in t for t in texts)
        page.close()
    finally:
        set_lang(previous)


def test_report_shows_the_coverage_line(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    from reporting.pdf_export import build_pdf_report
    session = _live_session()
    pdf = build_pdf_report(tmp_path / "cov.pdf", session, None, None, 1, lang="en")
    with pymupdf.open(pdf) as doc:
        text = " ".join(" ".join(p.get_text() for p in doc).split())
    assert "Reading coverage" in text and "failed" in text.lower()
