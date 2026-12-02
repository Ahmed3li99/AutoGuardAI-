"""Simulated OBD evidence through storage, verdict, screen and PDF; no vehicle involved."""
import json
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ai.explain import diagnostic_summary, verdict
from core.data_sources.obd_optional import OBDDataSource, READ_ONLY_PIDS
from database.connection import connect
from database.repositories import Repository


ENGINE, TRANSMISSION = 2, 4   # python-obd 0.7.3 ECU flags


class Response:
    def __init__(self, value, responders=((0, ENGINE),)):
        self.value = value
        self.messages = [SimpleNamespace(tx_id=tx, ecu=ecu) for tx, ecu in responders]

    def is_null(self):
        return self.value is None


class Connection:
    def __init__(self, codes, mil, pending=(), responders=((0, ENGINE),), supported=None):
        self.codes, self.mil, self.responders = codes, mil, responders
        self.pending = None if pending is None else list(pending)   # None: the request fails
        self.supported = supported or {"RPM", "GET_DTC", "GET_CURRENT_DTC", "GET_PERMANENT_DTC", "STATUS"}
        self.connected = True

    def is_connected(self):
        return self.connected

    def supports(self, command):
        return command.name in self.supported

    def query(self, command):
        if command.name == "GET_DTC":
            return Response(self.codes, self.responders)
        if command.name == "GET_CURRENT_DTC":
            return Response(self.pending, self.responders)
        if command.name == "GET_PERMANENT_DTC":
            return Response([], self.responders)
        if command.name == "STATUS":
            return Response(SimpleNamespace(MIL=self.mil))
        return Response(900)

    def close(self):
        pass


def acquire(codes, mil, read=True, drop_during_scan=False, **kw):
    conn = Connection(codes, mil, **kw)
    commands = SimpleNamespace(**{name: SimpleNamespace(name=name)
                                  for name in [*READ_ONLY_PIDS, "GET_DTC", "GET_CURRENT_DTC",
                                               "GET_PERMANENT_DTC", "STATUS"]})
    obd = SimpleNamespace(commands=commands, OBD=lambda *a, **kw: conn,
                          ECU=SimpleNamespace(ENGINE=ENGINE, TRANSMISSION=TRANSMISSION))
    source = OBDDataSource("COM3", enabled=True, obd_module=obd, clock=lambda: 1000.0)
    source.open()
    if read:
        conn.connected = not drop_during_scan   # the link is down only while the scan runs
        source.read_dtcs()
        conn.connected = True
    source.poll_once()
    return source.read_session()


@pytest.mark.parametrize(("codes", "mil", "status", "level", "english"), [
    ([("P0118", "ECT circuit high")], True, "ok", "attention", "P0118"),
    ([], False, "ok", "none", "returned no stored codes"),
    (None, None, "failed", "none", "scan was incomplete"),
    ([], True, "ok", "attention", "MIL: on"),
])
def test_scan_roundtrip_and_verdict(tmp_path, codes, mil, status, level, english):
    session = acquire(codes, mil)
    repo = Repository(connect(tmp_path / "flow.sqlite3"))
    sid = repo.save_session(session)
    repo.conn.close()
    repo = Repository(connect(tmp_path / "flow.sqlite3"))
    loaded, _ = repo.load_session(sid)
    scan = loaded.meta.diagnostic_scan
    assert scan == session.meta.diagnostic_scan
    assert scan["status"] == status and scan["mil"] is mil
    assert scan["source"] == "obd:COM3" and scan["scanned_at"]
    assert english in diagnostic_summary(loaded, "en")
    assert verdict([], None, loaded)["level"] == level
    if status == "failed":
        assert verdict([], None, loaded)["partial"]


def test_historical_session_without_scan(tmp_path):
    session = acquire([], False)
    repo = Repository(connect(tmp_path / "history.sqlite3"))
    sid = repo.save_session(session)
    metadata = json.loads(repo.conn.execute("SELECT meta_json FROM sessions WHERE id=?", (sid,)).fetchone()[0])
    metadata.pop("diagnostic_scan", None)
    with repo.conn:
        repo.conn.execute("UPDATE sessions SET meta_json=? WHERE id=?", (json.dumps(metadata), sid))
    loaded, _ = repo.load_session(sid)
    assert "No diagnostic scan was saved" in diagnostic_summary(loaded, "en")
    assert "لا يوجد" in diagnostic_summary(loaded, "ar")


@pytest.mark.parametrize("language", ["en", "ar"])
def test_code_visible_in_results_and_pdf(qapp, tmp_path, language):
    import sklearn  # noqa: F401 - load scientific stack before Qt's import hook
    pytest.importorskip("PySide6")
    pymupdf = pytest.importorskip("pymupdf")
    from app.state import AppState
    from PySide6.QtWidgets import QLabel
    from app.i18n import lang, set_lang
    from app.pages.results_page import ResultsPage
    from reporting.pdf_export import build_pdf_report

    app = qapp
    repo = Repository(connect(tmp_path / "screen.sqlite3"))
    sid = repo.save_session(acquire([("P0118", "ECT circuit high")], True))
    loaded, quality = repo.load_session(sid)
    state = AppState(repo)
    state.set_session(loaded, quality, sid)
    previous = lang()
    try:
        set_lang(language)
        page = ResultsPage(state, lambda: None)
        app.processEvents()
        assert any("P0118" in label.text() for label in page.findChildren(QLabel))
        pdf = build_pdf_report(tmp_path / f"{language}.pdf", loaded, quality, None, sid, lang=language)
        with pymupdf.open(pdf) as doc:
            assert "P0118" in "\n".join(p.get_text() for p in doc)
        page.close()
    finally:
        set_lang(previous)


def test_pending_codes_definitions_and_module(tmp_path):
    session = acquire([("P0118", "Engine Coolant Temperature Circuit High"), ("P1751", "")], False,
                      pending=[("P0300", "Random Misfire Detected")])
    repo = Repository(connect(tmp_path / "pending.sqlite3"))
    loaded, _ = repo.load_session(repo.save_session(session))
    scan = loaded.meta.diagnostic_scan
    assert scan["codes"] == ["P0118", "P1751"]
    assert scan["pending"] == {"status": "ok", "codes": ["P0300"]}
    by_code = {d["code"]: d for d in scan["details"]}
    assert by_code["P0118"]["definition"] == "generic" and by_code["P0118"]["kind"] == "stored"
    assert by_code["P1751"]["definition"] == "none" and by_code["P1751"]["description"] == ""
    assert by_code["P0300"]["kind"] == "pending" and by_code["P0300"]["module"] == "engine"
    text = diagnostic_summary(loaded, "en")
    assert "P0118" in text and "generic definition" in text
    assert "P1751" in text and "no generic definition" in text
    assert "Pending codes: P0300" in text and "engine" in text
    assert verdict([], None, loaded)["level"] == "attention"


def test_pending_only_needs_follow_up():
    session = acquire([], False, pending=[("P0300", "Random Misfire Detected")])
    assert verdict([], None, session)["level"] == "attention"


def test_several_responders_leave_module_unknown():
    session = acquire([("P0118", "x")], False, responders=((0, ENGINE), (1, TRANSMISSION)))
    detail = session.meta.diagnostic_scan["details"][0]
    assert detail["module"] is None
    assert "module unknown" in diagnostic_summary(session, "en")


def test_scan_without_connection_is_not_run():
    session = acquire([("P0118", "x")], True, drop_during_scan=True)
    scan = session.meta.diagnostic_scan
    assert scan["status"] == "not_run" and scan["codes"] == [] and scan["mil"] is None
    assert scan["pending"]["status"] == "not_run"
    assert "not run" in diagnostic_summary(session, "en")
    assert verdict([], None, session)["partial"]


def test_unsupported_and_skipped_scan_are_distinct():
    unsupported = acquire([], None, supported={"RPM"})
    assert unsupported.meta.diagnostic_scan["status"] == "unsupported"
    assert "not supported" in diagnostic_summary(unsupported, "en")
    assert acquire([], None, read=False).meta.diagnostic_scan is None


def test_diagnostic_csv_and_history_brief(tmp_path):
    import pandas as pd

    from ai.explain import scan_brief
    from reporting.csv_export import diagnostic_scan_frame, export_diagnostic_csv

    session = acquire([("P0118", "ECT circuit high")], True, pending=[("P0300", "Misfire")])
    frame = diagnostic_scan_frame(session, 7)
    assert frame["code"].dropna().tolist() == ["P0118", "P0300"]
    assert frame["kind"].tolist() == ["stored", "pending", "permanent"]
    assert frame.loc[2, "kind_status"] == "ok" and pd.isna(frame.loc[2, "code"])
    assert set(frame["mil"]) == {True} and set(frame["session_id"]) == {7}
    csv = pd.read_csv(export_diagnostic_csv(session, tmp_path / "codes.csv", 7))
    assert csv.loc[0, "scan_status"] == "ok" and csv.loc[0, "definition"] == "generic"
    empty = diagnostic_scan_frame(acquire([], False), 1)
    assert empty["kind"].tolist() == ["stored", "pending", "permanent"]
    assert empty["kind_status"].eq("ok").all() and empty["code"].isna().all()
    assert len(diagnostic_scan_frame(acquire([], None, read=False))) == 0

    repo = Repository(connect(tmp_path / "history.sqlite3"))
    repo.save_session(session)
    listed = repo.list_sessions()
    assert "P0118" in scan_brief(listed.loc[0, "meta_json"], "en")
    assert "MIL on" in scan_brief(listed.loc[0, "meta_json"], "en")
    assert scan_brief(None, "en") == "No scan saved"


@pytest.mark.parametrize("language", ["en", "ar"])
def test_history_column_and_codes_export_button(qapp, tmp_path, language):
    import sklearn  # noqa: F401 - load scientific stack before Qt's import hook
    pytest.importorskip("PySide6")

    from app.i18n import lang, set_lang
    from app.pages.home_page import HomePage
    from app.pages.report_page import ReportPage
    from app.state import AppState

    app = qapp
    repo = Repository(connect(tmp_path / "ui.sqlite3"))
    sid = repo.save_session(acquire([("P0118", "ECT circuit high")], True))
    plain = acquire([], None, read=False)
    previous = lang()
    try:
        set_lang(language)
        state = AppState(repo)
        home = HomePage(state, lambda: None, lambda: None)
        home.refresh()
        headers = [home.table.horizontalHeaderItem(c).text() for c in range(home.table.columnCount())]
        column = headers.index("Code scan" if language == "en" else "فحص الأكواد")
        assert "P0118" in home.table.item(0, column).text()
        report = ReportPage(state)
        loaded, quality = repo.load_session(sid)
        state.set_session(loaded, quality, sid)
        app.processEvents()
        assert report.b_codes.isEnabled()
        state.set_session(plain, None, None)
        app.processEvents()
        assert not report.b_codes.isEnabled() and report.b_codes.toolTip()
        home.close()
        report.close()
    finally:
        set_lang(previous)


# REV-003 (tasks/reviews.md): one failed scan must neither hide the other's codes nor be hidden by them.
@pytest.mark.parametrize(("stored", "pending", "shown", "failed_kind"), [
    ([], None, "No codes", "pending"),
    (None, [("P0300", "Random Misfire Detected")], "P0300", "stored"),
])
def test_partial_scan_survives_reopen_in_history_summary_verdict_and_pdf(tmp_path, stored, pending, shown, failed_kind):
    pymupdf = pytest.importorskip("pymupdf")
    from ai.explain import scan_brief
    from reporting.pdf_export import build_pdf_report

    repo = Repository(connect(tmp_path / "partial.sqlite3"))
    sid = repo.save_session(acquire(stored, False, pending=pending))
    repo.conn.close()
    repo = Repository(connect(tmp_path / "partial.sqlite3"))
    loaded, _ = repo.load_session(sid)
    brief = scan_brief(repo.list_sessions().loc[0, "meta_json"], "en")
    assert shown in brief and f"{failed_kind} scan incomplete" in brief.lower()
    summary = diagnostic_summary(loaded, "en")
    assert f"{failed_kind}-code scan was incomplete" in summary
    if shown.startswith("P"):
        assert shown in summary
    v = verdict([], None, loaded)
    assert v["partial"]
    assert v["level"] == ("attention" if shown.startswith("P") else "none")
    pdf = build_pdf_report(tmp_path / "partial.pdf", loaded, None, None, sid, lang="en")
    with pymupdf.open(pdf) as doc:
        text = " ".join(" ".join(p.get_text() for p in doc).split())
    assert f"{failed_kind}-code scan was incomplete" in text
    if shown.startswith("P"):
        assert shown in text


def test_all_scans_empty_stays_a_distinct_clean_result():
    from ai.explain import scan_brief
    session = acquire([], False, pending=[])
    assert scan_brief({"diagnostic_scan": session.meta.diagnostic_scan}, "en") == "No codes"
    v = verdict([], None, session)
    assert v["level"] == "none" and not v["scan_incomplete"]


def test_warning_keeps_priority_and_still_reports_the_incomplete_scan():
    from ai.events import Alert, AnalysisResult
    from ai.explain import findings
    session = acquire(None, False, pending=[])
    rule = Alert(0, 30, "warning", "rule:coolant_high", "heuristic_rule", ["coolant_temp_c"], "hot")
    result = AnalysisResult([rule], {}, {"rules": {"status": "ok"}}, {}, {})
    v = verdict(findings(result, session), result, session)
    assert v["level"] == "warning" and v["partial"] and v["scan_incomplete"]
    assert "did not complete" in v["en_sub"]
