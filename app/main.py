"""Application entry point."""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler


def setup_logging() -> None:
    from core.paths import user_data_dir
    log_dir = user_data_dir() / "logs"
    log_dir.mkdir(exist_ok=True)
    handler = RotatingFileHandler(log_dir / "autoguard.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def selftest(out_dir: str) -> int:
    """Headless end-to-end check of the (frozen) app: bundled sample -> validate ->
    all detectors -> SQLite -> PDF/CSV. Writes selftest.json into out_dir."""
    import json
    import time
    from pathlib import Path

    from ai.model_registry import ModelRegistry
    from ai.pipeline import run_analysis
    from core.data_sources.files import RecordedFileSource
    from core.paths import SAMPLE_DIR, resource_root
    from database.connection import connect
    from database.repositories import Repository
    from reporting.csv_export import export_alerts_csv
    from reporting.pdf_export import build_pdf_report

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    res: dict = {"frozen": bool(getattr(sys, "frozen", False)), "resource_root": str(resource_root())}
    try:
        t0 = time.perf_counter()
        src = RecordedFileSource(SAMPLE_DIR / "toyota_carobd_long10.csv")
        s = src.read_session()
        repo = Repository(connect(out / "selftest.sqlite3"))
        sid = repo.save_session(s, src.quality.to_dict())
        r = run_analysis(s, ModelRegistry())
        repo.save_analysis(sid, r)
        s2, q2 = repo.load_session(sid)
        _, r2 = repo.load_latest_analysis(sid)
        build_pdf_report(out / "selftest_report_en.pdf", s2, q2, r2, sid, lang="en")
        build_pdf_report(out / "selftest_report_ar.pdf", s2, q2, r2, sid, lang="ar")
        export_alerts_csv(s2, r2, out / "selftest_alerts.csv", sid)
        from ai.explain import findings
        fs = findings(r2, s2)
        # demo with injected faults must be found and explained
        from core.data_sources.synthetic_demo import SyntheticDemoDataSource
        demo = SyntheticDemoDataSource().read_session()
        dfs = findings(run_analysis(demo, ModelRegistry()), demo)
        # simulated adapter through the live OBD code path (not a hardware test)
        from core.data_sources.obd_optional import OBDDataSource
        from core.data_sources.obd_simulator import simulated_obd_module
        sim = OBDDataSource(None, enabled=True, obd_module=simulated_obd_module(), simulated=True)
        sim.open()
        sim_vals = sim.poll_once().values
        sim.close()
        # car adaptation inside the frozen build (scenario lab and what-if moved to research/, T4)
        from ai.normal_behavior import NormalBehaviorModel
        from ai.personal import adapt_base_model
        from core.preprocessing.resample import resample_1hz
        from core.schema import DataOrigin, NormalizedSession, SessionMetadata, TimeBasis
        lab_reg = ModelRegistry()
        frames = [resample_1hz(x.data, x.signals)[0] for x in (s, RecordedFileSource(SAMPLE_DIR / "toyota_carobd_ufpe7.csv").read_session())]
        for f in frames:                    # a "hotter" car, so the adaptation code path really runs
            f["coolant_temp_c"] = f["coolant_temp_c"] + 6.0
        base_nbm = lab_reg.expected_vs_actual()
        adapted = adapt_base_model(base_nbm, frames[:1], frames[1:], {"version": "selftest"})
        # other cars: an RPM + speed-only log uses the drivetrain model; a hybrid profile skips "0 RPM moving"
        dt_df = frames[0][["t_s", "rpm", "speed_kmh"]].copy()
        dt_df.loc[600:640, "rpm"] = 0.0
        dt_sess = NormalizedSession(dt_df, SessionMetadata(source_name="rpm_speed_only", origin=DataOrigin.RECORDED,
                                                           time_basis=TimeBasis.RELATIVE_RECORDED))
        dt_r = run_analysis(dt_sess, ModelRegistry(powertrain="hybrid"))
        res.update(drivetrain_variant=dt_r.detector_status["expected_vs_actual"].get("variant"),
                   hybrid_rpm0_alerts=sum(a.detector == "consistency:moving_rpm0" for a in dt_r.alerts))
        assert res["drivetrain_variant"] == "drivetrain" and res["hybrid_rpm0_alerts"] == 0
        from ai.consistency import run_consistency
        glitch = frames[0].copy()
        glitch.loc[300, "rpm"] = 11596.0             # real Ford-log glitch value
        from PySide6.QtGui import QGuiApplication
        if QGuiApplication.instance() is None:          # pixmaps need a Qt app; offscreen = no window
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            _qt = QGuiApplication(["selftest"])
        from app.icons import app_icon, logo_path, pixmap
        res["brand_assets"] = {"logo": Path(logo_path(64)).exists(), "app_icon_sizes": len(app_icon().availableSizes()),
                               "line_icon": not pixmap("home", "#000000", 20).isNull()}
        assert all(res["brand_assets"].values())
        res["spike_check"] = sorted({a.detector for a in run_consistency(glitch) if a.detector.endswith("_spike")})
        assert res["spike_check"] == ["consistency:rpm_spike"]
        res.update(adaptation_car_map=adapted.meta.get("car_map"),
                   consistency_status=r.detector_status.get("consistency", {}).get("status"))
        assert isinstance(base_nbm, NormalBehaviorModel)
        from ai.case_result import build_case_result
        case = build_case_result(fs, r2, s2, q2)            # T13: the one case result
        res.update(ok=True, rows=len(s.data), quality=src.quality.status, n_alerts=len(r.alerts),
                   status=case.status, verdict=case.headline["en"], result_version=case.version,
                   findings=[f.en["title"] for f in fs if f.confidence != "low"],
                   demo_findings=[f"{f.severity}: {f.en['title']}" for f in dfs if f.confidence != "low"],
                   simulated_adapter_signals=sorted(sim_vals), detectors=r.detector_status,
                   timing_s=r.timing_s, total_s=round(time.perf_counter() - t0, 2),
                   persisted_alerts=len(r2.alerts))
    except Exception as e:  # report, don't crash silently
        import traceback
        res.update(ok=False, error=f"{type(e).__name__}: {e}", traceback=traceback.format_exc())
    mode = os.environ.get("AUTOGUARD_SELFTEST_MECHANIC", "")
    if mode:                         # opt-in: the mechanic's models are GBs and not on every computer
        try:
            res["mechanic"] = mechanic_check(ask=mode == "ask")
        except Exception as e:  # noqa: BLE001 - reported in selftest.json like the rest
            import traceback
            res["mechanic"] = {"status": "error", "error": f"{type(e).__name__}: {e}",
                               "traceback": traceback.format_exc()}
        if res["mechanic"]["status"] == "error":
            res["ok"] = False
    (out / "selftest.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    return 0 if res.get("ok") else 1


def mechanic_check(ask: bool = False) -> dict:
    """The mechanic's local models, from where the app looks for them (ai/model_paths), loaded the way the page
    loads them and run once. With ask=True one full question also goes through the local chat model (Ollama).
    A computer without the models reports models_missing, which is not a failure of the program."""
    import time

    from ai.model_paths import missing_files, model_dirs
    dirs = model_dirs()
    out: dict = {"dirs": {k: str(v) for k, v in dirs.items()}}
    missing = missing_files(dirs)
    if missing:
        return {**out, "status": "models_missing", "missing": missing}
    from app.pages.mechanic_page import default_ask, load_models
    t0 = time.perf_counter()
    models = load_models()
    out.update(backend=models.embedding.backend, load_s=round(time.perf_counter() - t0, 1),
               top_system=models.top("The car overheats in traffic and the cooling fan never turns on", 1)[0][0],
               similar_cases=len(models.similar("The brakes squeal when I stop", 3)))
    if ask:
        t0 = time.perf_counter()
        answer = default_ask("العربية بتسخن في الزحمة والمروحة مش بتلف", session=None)
        out["ask"] = {"seconds": round(time.perf_counter() - t0, 1), "status": answer.status,
                      "urgency": answer.urgency, "causes": len(answer.ranked_causes),
                      "question": bool(answer.question), "reply_chars": len(answer.reply or "")}
    return {**out, "status": "ok"}


def main(argv: list[str] | None = None) -> int:
    # Never reach out to the Hugging Face Hub at runtime.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    setup_logging()
    args = argv if argv is not None else sys.argv
    if "--selftest" in args:
        i = args.index("--selftest")
        return selftest(args[i + 1] if len(args) > i + 1 else ".")
    from PySide6.QtWidgets import QApplication

    from app.main_window import MainWindow
    from app.state import AppState
    from app.theme import QSS, configure_pyqtgraph
    from database.connection import connect
    from database.repositories import Repository

    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("AutoGuard AI")
    from app.theme import load_fonts
    load_fonts()
    app.setStyleSheet(QSS)
    from app.icons import app_icon
    app.setWindowIcon(app_icon())
    configure_pyqtgraph()
    state = AppState(Repository(connect()))
    win = MainWindow(state)
    win.show()
    if os.environ.get("AUTOGUARD_SMOKE_TEST") == "1":   # used by tests / packaging check
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1500, app.quit)
    lock_out = os.environ.get("AUTOGUARD_SMOKE_CODING_LOCK")
    if lock_out:                                        # packaging check: the coding lock refuses wrong values
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1000, lambda: gui_coding_lock_check(win, lock_out, app))
        QTimer.singleShot(60_000, app.quit)             # backstop
    mechanic_out = os.environ.get("AUTOGUARD_SMOKE_MECHANIC")
    if mechanic_out:                                    # packaging check: the mechanic from the real window
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1000, lambda: gui_mechanic_check(win, mechanic_out, app))
        QTimer.singleShot(int((_smoke_timeout_s() + 60) * 1000), app.quit)   # backstop: never hang a check
    return app.exec()


def _smoke_timeout_s() -> float:
    """How long the window mechanic check waits for a reply (AUTOGUARD_SMOKE_TIMEOUT_S, default 600 s)."""
    try:
        return max(0.0, float(os.environ.get("AUTOGUARD_SMOKE_TIMEOUT_S", "600")))
    except ValueError:
        return 600.0


def coding_lock_fingerprint() -> str:
    """Fingerprint of the lock's stored salt and digest (never of a password), to show the build checks what the
    source checks."""
    import hashlib

    from app.personal.access import password_matches
    consts = [c for c in password_matches.__code__.co_consts if isinstance(c, str) and len(c) >= 32]
    return hashlib.sha256("|".join(consts).encode("ascii")).hexdigest()


def gui_coding_lock_check(win, out_path: str, app, quit_after: bool = True) -> dict:
    """Open the coding section from the running window and try wrong values on its lock: each must be refused,
    the box cleared and the section left closed. Only the kind of each attempt is written, never a value."""
    import json
    from pathlib import Path

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from app.pages.personal_coding import AccessDialog, CodingPage
    attempts = [("eight digits", "73519624"), ("letters", "abcdefgh"), ("seven digits", "7351962"), ("empty", "")]
    seen: list[dict] = []

    def drive() -> None:
        gate = QApplication.activeModalWidget()
        if not isinstance(gate, AccessDialog):
            seen.append({"kind": "dialog", "error": "the lock did not open"})
            return
        for kind, value in attempts:
            gate.password.setText(value)
            gate.accept()
            seen.append({"kind": kind, "refused": gate.isVisible() and gate.result() != 1,
                         "cleared": gate.password.text() == "", "message": bool(gate.feedback.text())})
        gate.reject()

    QTimer.singleShot(300, drive)
    win.open_coding()
    opened = any(isinstance(w, CodingPage) for w in QApplication.allWidgets())
    ok = (len(seen) == len(attempts) and not opened
          and all(a.get("refused") and a.get("cleared") and a.get("message") for a in seen))
    report = {"outcome": "ok" if ok else "failed", "attempts": seen, "coding_page_opened": opened,
              "lock_fingerprint": coding_lock_fingerprint()}
    Path(out_path).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if quit_after:
        app.quit()
    return report


def gui_mechanic_check(win, out_path: str, app, timeout_s: float | None = None) -> None:
    """Ask the mechanic from the running window, with the window's own state, page and worker job (the path the
    owner clicks, which the --selftest path did not cover), then write what the page showed and quit. A reply that
    does not come in time is written as "timeout", so a slow machine is reported rather than lost."""
    import json
    from pathlib import Path

    from PySide6.QtCore import QTimer

    from app.pages.mechanic_page import MechanicPage
    page = MechanicPage(win.state)
    page.text.setPlainText("العربية بتسخن في الزحمة والمروحة مش بتلف")
    written: list[str] = []

    def write(outcome: str) -> None:
        if written:                                     # the first outcome stands
            return
        written.append(outcome)
        Path(out_path).write_text(json.dumps({"outcome": outcome, "shown": page.reply_lbl.text()[:800],
                                              "frozen": bool(getattr(sys, "frozen", False))},
                                             ensure_ascii=False, indent=1), encoding="utf-8")
        if outcome == "done":
            app.quit()
        else:
            app.exit(1)                                 # a failed or timed-out check never ends as success
    show, fail = page._show, page._fail
    # Wrapped before submit() connects them, so even an instant failure is seen (no race with the worker).
    def outcome_of(ans) -> str:
        """REV-066: done only for a written reply; an answer without one (the chat model down) is no_reply."""
        reply = getattr(ans, "reply", None)
        written_reply = isinstance(reply, str) and bool(reply.strip())
        return "done" if getattr(ans, "status", "ok") == "ok" and written_reply else "no_reply"
    page._show = lambda ans: (show(ans), write(outcome_of(ans)))
    page._fail = lambda message: (fail(message), write("failed"))
    limit = _smoke_timeout_s() if timeout_s is None else timeout_s
    QTimer.singleShot(int(limit * 1000), lambda: write("timeout"))
    page.submit()


if __name__ == "__main__":
    sys.exit(main())
