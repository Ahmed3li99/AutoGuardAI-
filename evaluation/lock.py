"""Protocol freeze lock: a final evaluation may run only against the exact protocol text that was frozen.

The lock file records the SHA-256 of the protocol and of every sealed final-test file. Freezing is the
evaluation authority's act (docs/evaluation/protocol-expected-range-v1.md §11); this module only makes
the frozen state checkable, so a threshold cannot move after the test has been opened.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path


class ProtocolNotFrozen(RuntimeError):
    pass


def sha256_file(path: Path | str) -> str:
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def freeze(protocol: Path | str, lock: Path | str, frozen_by: str, sealed_files: list[Path | str] = ()) -> dict:
    """Write the lock. Refuses to overwrite an existing lock: a changed protocol needs a new version."""
    lock = Path(lock)
    if not sealed_files:
        raise ValueError("A final test needs sealed test files; freeze with the final-test files listed.")
    if lock.exists():
        raise FileExistsError(f"{lock} already exists; issue a new protocol version instead of re-freezing.")
    record = {
        "protocol": str(protocol),
        "protocol_sha256": sha256_file(protocol),
        "frozen_by": frozen_by,
        "frozen_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "sealed_files": {str(p): sha256_file(p) for p in sealed_files},
    }
    with lock.open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return record


def require_frozen(protocol: Path | str, lock: Path | str) -> dict:
    """The lock record, or ProtocolNotFrozen when there is no lock, the protocol changed since, no test
    file was sealed, or a sealed test file changed or disappeared. Call it before reading any test data."""
    lock = Path(lock)
    if not lock.exists():
        raise ProtocolNotFrozen(f"Protocol {protocol} is not frozen (no {lock.name}); final evaluation refused.")
    record = json.loads(lock.read_text(encoding="utf-8"))
    if sha256_file(protocol) != record.get("protocol_sha256"):
        raise ProtocolNotFrozen(f"Protocol {protocol} changed after it was frozen; final evaluation refused.")
    if not record.get("sealed_files"):
        raise ProtocolNotFrozen(f"{lock.name} lists no sealed test files; final evaluation refused.")
    bad = verify_sealed_files(record)
    if bad:
        raise ProtocolNotFrozen(f"Sealed test files changed or missing since freezing: {bad}; "
                                "final evaluation refused.")
    return record


def verify_sealed_files(record: dict) -> list[str]:
    """Sealed final-test files that are missing or no longer match their frozen hash."""
    bad = []
    for path, digest in record.get("sealed_files", {}).items():
        if not Path(path).exists() or sha256_file(path) != digest:
            bad.append(path)
    return bad
