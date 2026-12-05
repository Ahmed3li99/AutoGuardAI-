"""REV-062: the one-shot urgency measurement decides as the app does, reveals nothing early, and runs only once."""
import hashlib
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))

from eval_urgency_holdout import app_urgency, ids_fingerprint, run

LABELS = ["stop_now", "soon", "routine", "soon"]


def _setup(tmp_path, excluded=("h4",), fingerprint=None):
    cases = [{"id": f"h{i}", "complaint_ar": f"شكوى {i}", "system": "brakes", "urgency": lab}
             for i, lab in enumerate(LABELS, 1)]
    holdout = tmp_path / "urgency_holdout_v1.json"
    holdout.write_text(json.dumps({"cases": cases}, ensure_ascii=False), encoding="utf-8")
    eligible = [c["id"] for c in cases if excluded is None or c["id"] not in excluded]
    entry = {"sha256": hashlib.sha256(holdout.read_bytes()).hexdigest(), "rows": 4,
             "excluded_ids": None if excluded is None else list(excluded),
             "eligible_ids_sha256": fingerprint or ids_fingerprint(eligible), "evaluations": []}
    frozen = tmp_path / "FROZEN.json"
    frozen.write_text(json.dumps({holdout.name: entry}), encoding="utf-8")
    return holdout, frozen, tmp_path / "out.json"


def _ask(complaint, models, answer_chat=None):
    return SimpleNamespace(urgency="stop_now" if complaint.endswith("1") else "soon", translation="x")


def _run(holdout, frozen, out, lines, ask=_ask, up=True):
    return run(holdout, frozen, out, load_models=SimpleNamespace, server_up=lambda: up, ask=ask, say=lines.append)


def test_the_measurement_decides_like_the_app_when_the_urgency_judge_fails(monkeypatch):
    """With the judge's reply unreadable the app keeps the ranker's level; the measurement must too (REV-062)."""
    import urllib.request

    from ai import causes
    from ai.mechanic import ask_mechanic

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        system = json.loads(req.data.decode("utf-8"))["messages"][0]["content"]
        if system == causes.RANK_PROMPT:
            content = '{"facts": [], "causes": ["fan relay"], "question": "q", "urgency": "soon"}'
        elif system == causes.URGENCY_PROMPT:
            content = "no json"                                        # the urgency judge fails
        else:
            content = "The car overheats in traffic"                   # translation (and the app's writer)
        return Reply(json.dumps({"message": {"content": content}}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    models = SimpleNamespace(top=lambda t, k: [("cooling", 1.0)], similar=lambda t, k: [])
    app = ask_mechanic("العربية بتسخن في الزحمة", models)                # the app's own defaults
    assert app_urgency("العربية بتسخن في الزحمة", models) == (app.urgency, True) and app.urgency == "soon"


def test_nothing_is_used_when_a_check_fails(tmp_path):
    lines = []
    for kwargs, message in (({"excluded": None}, "excluded_ids"), ({"excluded": ("h9",)}, "not in the set"),
                            ({"fingerprint": "0" * 64}, "fingerprint")):
        holdout, frozen, out = _setup(tmp_path, **kwargs)
        with pytest.raises(SystemExit, match=message):
            _run(holdout, frozen, out, lines)
        assert json.loads(frozen.read_text())[holdout.name]["evaluations"] == []
    holdout, frozen, out = _setup(tmp_path)
    with pytest.raises(SystemExit, match="does not answer"):
        _run(holdout, frozen, out, lines, up=False)                    # an outage is not the model's decision
    holdout.write_text(holdout.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(SystemExit, match="changed after freezing"):
        _run(holdout, frozen, out, lines)
    assert json.loads(frozen.read_text())[holdout.name]["evaluations"] == [] and lines == [] and not out.exists()


def test_a_complete_run_shows_counters_only_and_records_the_attempt_once(tmp_path):
    holdout, frozen, out = _setup(tmp_path)
    lines = []
    result = _run(holdout, frozen, out, lines)
    assert lines[:3] == ["1/3", "2/3", "3/3"] and len(lines) == 4       # no id, label or decision before the end
    assert result["stop_now_caught"] == "1/1" and result["false_stop_now"] == "0/2" and result["n"] == 3
    attempt = json.loads(frozen.read_text())[holdout.name]["evaluations"]
    assert len(attempt) == 1 and attempt[0]["status"] == "done" and attempt[0]["excluded"] == 1
    with pytest.raises(SystemExit, match="already used"):
        _run(holdout, frozen, out, [])


def test_an_interrupted_run_cannot_be_repeated(tmp_path):
    holdout, frozen, out = _setup(tmp_path)
    calls = []

    def breaks(complaint, models, answer_chat=None):
        calls.append(complaint)
        if len(calls) == 2:
            raise RuntimeError("power cut")
        return _ask(complaint, models)
    with pytest.raises(RuntimeError):
        _run(holdout, frozen, out, [], ask=breaks)
    assert json.loads(frozen.read_text())[holdout.name]["evaluations"][0]["status"] == "started"
    with pytest.raises(SystemExit, match="already used"):
        _run(holdout, frozen, out, [])


def test_two_runs_started_together_make_one_attempt_and_one_set_of_decisions(tmp_path):
    """Codex 00:39: a second run started while the first loads its models must not decide anything twice."""
    holdout, frozen, out = _setup(tmp_path)
    decisions, second = [], {}

    def ask(complaint, models, answer_chat=None):
        decisions.append(complaint)
        return _ask(complaint, models)

    def slow_load():                     # the second run starts and finishes while the first is still loading
        try:
            _run(holdout, frozen, out, [], ask=ask)
            second["result"] = "finished"
        except SystemExit as exc:
            second["result"] = str(exc)
        return SimpleNamespace()

    with pytest.raises(SystemExit, match="attempt on this set already exists"):
        run(holdout, frozen, out, load_models=slow_load, server_up=lambda: True, ask=ask, say=[].append)
    assert second["result"] == "finished" and len(decisions) == 3              # one run's decisions only
    attempts = json.loads(frozen.read_text())[holdout.name]["evaluations"]
    assert len(attempts) == 1 and attempts[0]["status"] == "done"


def test_a_leftover_attempt_marker_stops_a_run_before_any_decision(tmp_path):
    holdout, frozen, out = _setup(tmp_path)
    (tmp_path / (holdout.name + ".attempt")).write_text("{}", encoding="utf-8")
    decisions = []
    with pytest.raises(SystemExit, match="already exists"):
        _run(holdout, frozen, out, [], ask=lambda c, m, answer_chat=None: decisions.append(c))
    assert decisions == [] and json.loads(frozen.read_text())[holdout.name]["evaluations"] == []


def test_the_record_is_written_on_a_fresh_read_and_keeps_another_writers_change(tmp_path):
    holdout, frozen, out = _setup(tmp_path)

    def ask(complaint, models, answer_chat=None):    # someone else edits FROZEN.json during the run
        data = json.loads(frozen.read_text())
        data.setdefault("other_set.json", {"sha256": "x"})
        frozen.write_text(json.dumps(data))
        return _ask(complaint, models)
    _run(holdout, frozen, out, [], ask=ask)
    data = json.loads(frozen.read_text())
    assert "other_set.json" in data and data[holdout.name]["evaluations"][0]["status"] == "done"
