"""Check datasets/catalog.json against the files on this machine (fingerprints, splits, bundled samples).

Usage:  python experiments/check_data_catalog.py [--no-hash]     (exit code 1 when a problem is found)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation.catalog import load_catalog, validate  # noqa: E402

if __name__ == "__main__":
    report = validate(load_catalog(), verify_files="--no-hash" not in sys.argv)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(0 if report["ok"] else 1)
