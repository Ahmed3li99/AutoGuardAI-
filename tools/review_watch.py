"""Local review checkpoint. Run scan, review the changes, then accept that snapshot."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".local-review"


def write_json(path, data):
    STATE.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=STATE, delete=False) as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(f.name, path)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def scan():
    # Clean tracked files already have content IDs in the index. Hash only dirty or new files.
    files = {}
    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if row:
            meta, name = row.split(b"\t", 1)
            files[os.fsdecode(name)] = meta.decode().split()[1]
    for raw in git("ls-files", "-m", "-o", "--exclude-standard", "-z").split(b"\0"):
        if raw:
            name = os.fsdecode(raw)
            path = ROOT / name
            if path.is_file():
                with path.open("rb") as f:
                    files[name] = hashlib.file_digest(f, "sha256").hexdigest()
            else:
                files.pop(name, None)
    marker = STATE / "limit.json"
    return {"head": git("rev-parse", "HEAD").decode().strip(), "files": files,
            "limit": json.loads(marker.read_text(encoding="utf-8")) if marker.exists() else None}


def main(action):
    baseline, candidate = STATE / "reviewed.json", STATE / "candidate.json"
    if action == "rate-limit":
        event = json.load(sys.stdin)
        if event.get("hook_event_name") == "StopFailure" and event.get("error") == "rate_limit":
            write_json(STATE / "limit.json", {"utc": datetime.now(timezone.utc).isoformat(),
                                              "session": event.get("session_id")})
    elif action == "scan":
        current = scan()
        old = json.loads(baseline.read_text(encoding="utf-8")) if baseline.exists() else {"files": {}}
        changed = sorted(k for k in current["files"].keys() | old["files"].keys()
                         if old["files"].get(k) != current["files"].get(k))
        write_json(candidate, current)
        print(json.dumps({"changed": changed, "head_changed": old.get("head") != current["head"],
                          "new_limit": current["limit"] if current["limit"] != old.get("limit") else None}))
    elif action == "accept":
        os.replace(candidate, baseline)
    else:
        raise SystemExit("Use scan, accept or rate-limit")


if __name__ == "__main__":
    main(sys.argv[1])
