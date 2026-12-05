"""ONE-SHOT held-out check of the mechanic's urgency, decided exactly as the app decides it (REV-062).

The set (data/eval/urgency_holdout_v1.json, Gemini MSG-028) was frozen in data/eval/FROZEN.json from its SHA-256
and count before anyone on the model side read it. The order below keeps it from being measured twice or read early:

 1. the file's SHA-256 matches its FROZEN.json entry, and the entry has no attempt yet;
 2. the reviewer's excluded_ids is a list of ids that exist in the set, and the eligible ids (the rest, sorted and
    joined with LF) hash to the entry's eligible_ids_sha256, recorded by the reviewer;
 3. the local chat server answers (an outage must not be measured as the model's decision);
 4. the models load first (a failure there uses nothing up); then an exclusive marker next to the set
    (<set>.attempt) is created atomically, so of two runs started together only one continues, and the attempt is
    written to FROZEN.json, read afresh, BEFORE any label is used: an interrupted run cannot be repeated;
 5. each eligible case goes through ai.mechanic.ask_mechanic with the app's own defaults (cause ranker, urgency
    judge, core stop-now floor, and the ranker's level when the judge fails); only the reply writer is replaced,
    because the reply text does not change the urgency;
 6. only a counter is printed while it runs; labels are read after every decision is made; totals are printed
    at the end, and per-case rows go to the result file once the attempt is complete.

    .venv/Scripts/python.exe experiments/eval_urgency_holdout.py
Output: the attempt and its result in the set's FROZEN.json entry, and models/causes/urgency_holdout_result.json
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.causes import URGENCY, URGENCY_PROMPT, URGENCY_SAMPLES

HOLDOUT = ROOT / "data/eval/urgency_holdout_v1.json"
FROZEN_PATH = ROOT / "data/eval/FROZEN.json"
OUT = ROOT / "models/causes/urgency_holdout_result.json"


def ids_fingerprint(ids) -> str:
    """SHA-256 of the ids sorted and joined with LF, no line end after the last (as recorded in REV-062)."""
    return hashlib.sha256("\n".join(sorted(ids)).encode("utf-8")).hexdigest()


def no_reply(messages) -> str:
    return ""            # the reply text does not change the urgency; skipping the writer keeps the run short


def app_urgency(complaint: str, models, ask=None) -> tuple[str, bool]:
    """The urgency the app decides for this complaint, and whether the translation step answered."""
    if ask is None:
        from ai.mechanic import ask_mechanic as ask
    answer = ask(complaint, models, answer_chat=no_reply)
    return answer.urgency, answer.translation is not None


def metrics(rows: list[dict]) -> dict:
    stop = [r for r in rows if r["label"] == "stop_now"]
    other = [r for r in rows if r["label"] in ("soon", "routine")]
    return {"n": len(rows),
            "accuracy": round(sum(r["decided"] == r["label"] for r in rows) / len(rows), 4) if rows else None,
            "stop_now_caught": f"{sum(r['decided'] == 'stop_now' for r in stop)}/{len(stop)}",
            "false_stop_now": f"{sum(r['decided'] == 'stop_now' for r in other)}/{len(other)}",
            "routine_called_soon_or_worse": sum(r["label"] == "routine" and r["decided"] in ("stop_now", "soon")
                                                for r in rows),
            "undecided": sum(r["decided"] == "" for r in rows),
            "confusion": {lab: dict(Counter(r["decided"] or "undecided" for r in rows if r["label"] == lab))
                          for lab in URGENCY}}


def eligible_cases(holdout_path: Path, entry: dict) -> list[dict]:
    """Steps 1 and 2: the frozen file, no earlier attempt, and the reviewer's exclusions matching their fingerprint."""
    if hashlib.sha256(holdout_path.read_bytes()).hexdigest() != entry.get("sha256"):
        raise SystemExit("the set changed after freezing; not evaluating")
    if entry.get("evaluations"):
        raise SystemExit("this set was already used, or an attempt was started; a new frozen set is needed")
    excluded = entry.get("excluded_ids")
    if not isinstance(excluded, list) or not all(isinstance(i, str) for i in excluded):
        raise SystemExit("the reviewer has not written excluded_ids (a list of ids, possibly empty)")
    cases = json.loads(holdout_path.read_text(encoding="utf-8"))["cases"]
    ids = [c.get("id") for c in cases]
    if not all(isinstance(i, str) for i in ids) or len(set(ids)) != len(ids):
        raise SystemExit("case ids are missing or repeated")
    if set(excluded) - set(ids):
        raise SystemExit(f"{len(set(excluded) - set(ids))} excluded id(s) are not in the set")
    eligible = [c for c in cases if c["id"] not in set(excluded)]
    want = entry.get("eligible_ids_sha256")
    if not want or ids_fingerprint(c["id"] for c in eligible) != want:
        raise SystemExit("the eligible ids do not match the reviewer's fingerprint (eligible_ids_sha256)")
    return eligible


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _marker(holdout_path: Path) -> Path:
    return holdout_path.with_name(holdout_path.name + ".attempt")


def _reserve_marker(holdout_path: Path) -> None:
    """Step 4: an exclusive marker next to the set, created atomically by the operating system, so only one run
    gets past this line even when two passed the checks together (REV-062, Codex 00:39). It is never removed."""
    try:
        fd = os.open(_marker(holdout_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise SystemExit("an attempt on this set already exists (another run, or an earlier one); "
                         "nothing was decided") from None
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps({"started": _now(), "pid": os.getpid()}))


def _update_entry(frozen_path: Path, name: str, change) -> None:
    """Read FROZEN.json afresh and change only this set's entry, so a write never puts back a stale copy."""
    frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
    change(frozen[name])
    frozen_path.write_text(json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8")


def run(holdout_path: Path = HOLDOUT, frozen_path: Path = FROZEN_PATH, out_path: Path | None = None, load_models=None,
        server_up=None, ask=None, say=print) -> dict:
    if out_path is None:                    # v1 kept its first file name; any later set gets its own result file
        out_path = OUT if holdout_path.name == HOLDOUT.name else OUT.with_name(f"{holdout_path.stem}_result.json")
    frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
    entry = frozen.get(holdout_path.name)
    if entry is None:
        raise SystemExit("freeze the set in FROZEN.json (SHA-256 and count) before reading it")
    cases = eligible_cases(holdout_path, entry)
    if _marker(holdout_path).exists():
        raise SystemExit("an attempt on this set already exists (another run, or an earlier one); nothing was decided")
    if server_up is None:
        from ai.ollama_server import ensure_ollama as server_up
    if not server_up():
        raise SystemExit("the local chat server does not answer; nothing was used")
    if load_models is None:
        from app.pages.mechanic_page import load_models
    models = load_models()                       # before the reservation: a loading failure uses nothing up
    _reserve_marker(holdout_path)                # step 4: atomic; only one run continues past here
    started = _now()

    def reserve(fresh: dict) -> None:
        if fresh.get("evaluations"):
            raise SystemExit("this set was already used, or an attempt was started; a new frozen set is needed")
        fresh.setdefault("evaluations", []).append({"status": "started", "started": started, "n": len(cases)})
    _update_entry(frozen_path, holdout_path.name, reserve)
    rows = []
    for i, case in enumerate(cases, 1):
        t0 = time.perf_counter()
        decided, translated = app_urgency(case["complaint_ar"], models, ask=ask)
        rows.append({"id": case["id"], "system": case.get("system"), "decided": decided, "translated": translated,
                     "seconds": round(time.perf_counter() - t0, 1)})
        say(f"{i}/{len(cases)}")                                                  # step 6: a counter only
    for row, case in zip(rows, cases):                                           # labels read after all decisions
        row["label"] = case.get("urgency")
    result = {"date": _now(), "set": holdout_path.name, "excluded": len(entry["excluded_ids"]),
              "urgency_prompt_sha256": hashlib.sha256(URGENCY_PROMPT.encode("utf-8")).hexdigest()[:12],
              "samples": URGENCY_SAMPLES, "encoder": getattr(getattr(models, "embedding", None), "backend", None),
              "translation_failures": sum(not r["translated"] for r in rows),
              "mean_seconds": round(sum(r["seconds"] for r in rows) / len(rows), 1) if rows else None,
              **metrics(rows)}
    def finish(fresh: dict) -> None:
        ours = [a for a in fresh.get("evaluations", []) if a.get("started") == started and a.get("status") == "started"]
        if len(ours) != 1:
            raise SystemExit("the reserved attempt is no longer in FROZEN.json; result kept only in the output file")
        ours[0].update(status="done", **result)
    out_path.write_text(json.dumps({"result": result, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    _update_entry(frozen_path, holdout_path.name, finish)        # the output file is written first: never lost
    say(json.dumps(result, ensure_ascii=False, indent=1))
    return result


if __name__ == "__main__":
    # .venv/Scripts/python.exe experiments/eval_urgency_holdout.py urgency_holdout_v2.json   (a later frozen set)
    run(ROOT / "data/eval" / sys.argv[1]) if len(sys.argv) > 1 else run()
