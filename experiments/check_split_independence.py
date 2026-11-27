"""Check that no car appears in two partitions and list the held-out sets already exposed.

Usage:  python experiments/check_split_independence.py      (exit code 1 when a problem is found)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.independence import audit_project_splits  # noqa: E402

if __name__ == "__main__":
    report = audit_project_splits()
    sys.stdout.reconfigure(encoding="utf-8")   # the Windows console default cannot print "§"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(0 if report["ok"] else 1)
