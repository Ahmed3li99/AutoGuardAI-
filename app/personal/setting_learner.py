"""Learn where a setting lives in the owner's own car, by reading only.

No public reference gives the Sportage 2021's coding identifiers (search 5 Dec 2026: a commercial app
codes 37 settings over an ELM327 but does not publish them; Kia's dealer tool takes coding data by
VIN). So the owner teaches the program on his car:

1. ``snapshot`` reads a range of data identifiers from one module (0x22 only, default session).
2. The owner changes one setting from the car's own settings screen (an official, reversible path).
3. ``snapshot`` again, and ``diff`` shows which identifier, byte and bits changed.
4. ``learned_option`` records it as a candidate with both values. It is not an approved pack: writing it
   still needs the coding executor's approval, backup, identity check and read-back.

Identification identifiers (0xF180-0xF1FF: VIN, serial, part numbers) are never part of a sweep, so nothing
in a saved snapshot identifies the car. ``module_identity`` reads the module's part number, serial, hardware
and software (never the VIN) only to tell two readings apart, and keeps a short hash in memory; ``diff``
refuses two readings that differ in that hash or in the connection they were read on (REV-076).
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from app.personal.uds_client import UdsClient, UdsNegativeResponse, UdsTransportError

IDENTIFICATION = range(0xF180, 0xF200)
# Ranges worth reading on a Hyundai/Kia body module. 0xB0xx holds body data on these modules
# (a public Hyundai/Kia DID sheet lists 22B00C and 22B00E at 7A0/7A8); the rest are a first sweep.
DEFAULT_RANGES: tuple[range, ...] = (range(0xB000, 0xB100), range(0x0100, 0x0200), range(0xC000, 0xC100))
MAX_DIDS = 1024                     # one sweep stays within a few minutes on an ELM327
MAX_SILENT_IN_ROW = 5               # a module that stops answering ends the sweep instead of timing out 1000 times


@dataclass
class Snapshot:
    tx_id: str
    rx_id: str
    values: dict[int, bytes] = field(default_factory=dict)   # DID -> data
    refused: dict[int, int] = field(default_factory=dict)    # DID -> NRC (not supported, wrong session...)
    silent: list[int] = field(default_factory=list)          # no answer
    taken_at: str = ""
    link: str = ""          # the connection it was read on (port and connection number); in memory only
    identity: str = ""      # hash of the module's part number, serial, hardware and software; in memory only

    def to_json(self) -> dict:
        return {"tx_id": self.tx_id, "rx_id": self.rx_id, "taken_at": self.taken_at,
                "values": {f"{d:04X}": v.hex().upper() for d, v in sorted(self.values.items())},
                "refused": {f"{d:04X}": f"{n:02X}" for d, n in sorted(self.refused.items())},
                "silent": [f"{d:04X}" for d in self.silent]}

    @classmethod
    def from_json(cls, data: dict) -> Snapshot:
        return cls(data["tx_id"], data["rx_id"],
                   {int(d, 16): bytes.fromhex(v) for d, v in data.get("values", {}).items()},
                   {int(d, 16): int(n, 16) for d, n in data.get("refused", {}).items()},
                   [int(d, 16) for d in data.get("silent", [])], data.get("taken_at", ""))


def candidate_dids(ranges: Iterable[range] = DEFAULT_RANGES) -> list[int]:
    """The DIDs a sweep reads: identification is always left out, and the sweep is capped."""
    out = sorted({d for r in ranges for d in r if 0 <= d <= 0xFFFF and d not in IDENTIFICATION})
    if len(out) > MAX_DIDS:
        raise ValueError(f"too many identifiers for one sweep ({len(out)} > {MAX_DIDS})")
    return out


MODULE_IDENTITY_DIDS = (0xF187, 0xF18C, 0xF191, 0xF195)   # part number, serial, hardware, software; never F190


def module_identity(client: UdsClient, tx_id: str, rx_id: str) -> str:
    """A short hash of the module's own identity, to check that two readings came from the same module.
    Empty when the module answers none of them (then readings compare by connection only)."""
    client.target(tx_id, rx_id)
    parts = []
    for did in MODULE_IDENTITY_DIDS:
        try:
            parts.append(f"{did:04X}={client.read_did(did).hex()}")
        except (UdsNegativeResponse, UdsTransportError):
            continue
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16] if parts else ""


def snapshot(client: UdsClient, tx_id: str, rx_id: str, dids: Iterable[int],
             progress: Callable[[int, int], None] | None = None, *, link: str = "",
             identity: str = "") -> Snapshot:
    """Read each DID once with 0x22. Never changes the session or anything else on the module."""
    dids = [d for d in dids if d not in IDENTIFICATION]
    client.target(tx_id, rx_id)
    snap = Snapshot(tx_id, rx_id, taken_at=datetime.now(UTC).isoformat(timespec="seconds"), link=link,
                    identity=identity)
    for i, did in enumerate(dids, 1):
        try:
            snap.values[did] = client.read_did(did)
        except UdsNegativeResponse as exc:
            snap.refused[did] = exc.nrc
        except UdsTransportError as exc:
            snap.silent.append(did)
            if snap.silent[-MAX_SILENT_IN_ROW:] == dids[i - MAX_SILENT_IN_ROW:i]:
                raise UdsTransportError(
                    f"الوحدة {rx_id} بطّلت ترد ({MAX_SILENT_IN_ROW} قراءات ورا بعض). القراءة وقفت، ومفيش حاجة اتغيرت.") from exc
        if progress is not None:
            progress(i, len(dids))
    return snap


def diff(before: Snapshot, after: Snapshot) -> list[dict]:
    """Identifiers whose data changed between two snapshots of the same module, byte by byte and bit by bit."""
    if (before.tx_id, before.rx_id) != (after.tx_id, after.rx_id):
        raise ValueError("the two snapshots are of different modules")
    if before.link != after.link:
        raise ValueError("القراءتين مش من نفس التوصيلة (المنفذ أو الاتصال اتغيّر). ابدأ من «1» تاني.")
    if before.identity != after.identity:
        raise ValueError("القراءتين مش من نفس الوحدة (رقم القطعة أو السيريال أو السوفتوير اختلف). ابدأ من «1» تاني.")
    out = []
    for did in sorted(set(before.values) & set(after.values)):
        a, b = before.values[did], after.values[did]
        if a == b:
            continue
        changes = []
        for i in range(max(len(a), len(b))):
            x = a[i] if i < len(a) else None
            y = b[i] if i < len(b) else None
            if x != y:
                bits = [] if x is None or y is None else [n for n in range(8) if (x ^ y) >> n & 1]
                changes.append({"byte": i, "before": x, "after": y, "bits": bits})
        out.append({"did": did, "before": a, "after": b, "bytes": changes})
    return out


def is_single_setting(changes: list[dict]) -> bool:
    """One DID, and the lengths match: the clean case a learned option can come from. Anything wider
    (counters, several identifiers) needs another round with the same setting toggled back."""
    return len(changes) == 1 and len(changes[0]["before"]) == len(changes[0]["after"])


def module_fingerprint(software: bytes, part: bytes) -> str:
    """A short hash of the module's software and part number, so a learned option is tied to the module
    version without storing any identifier of the car."""
    return hashlib.sha256(software + b"|" + part).hexdigest()[:16]


def learned_option(name_ar: str, name_en: str, change: dict, tx_id: str, rx_id: str, module: str,
                   fingerprint: str, how_changed: str) -> dict:
    """A candidate option learned from the car: the identifier, the two values seen, and how the owner
    changed it. Status stays "learned" until approved; it is never a write by itself."""
    return {"id": f"learned_{change['did']:04X}", "status": "learned", "title_ar": name_ar, "title_en": name_en,
            "module_id": module, "tx_id": tx_id, "rx_id": rx_id, "identifier": f"{change['did']:04X}",
            "values": {"before": change["before"].hex().upper(), "after": change["after"].hex().upper()},
            "bytes": [{"byte": c["byte"], "bits": c["bits"]} for c in change["bytes"]],
            "module_fingerprint": fingerprint, "evidence": how_changed,
            "learned_at": datetime.now(UTC).isoformat(timespec="seconds")}


def save_learned(path: str | Path, option: dict) -> Path:
    """Add or replace one learned option in a local JSON file (kept on this PC)."""
    path = Path(path)
    items = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    items = [o for o in items if o.get("id") != option["id"]] + [option]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def learned_pack(option: dict, software_version: str) -> dict:
    """An autoguard_coding_pack_v1 for one learned option, so it goes through the same path as any pack: it is
    installed as simulation-only, the owner approves it for the car from the coding screen, and the executor
    checks the module identity and current value, keeps a backup and reads back after writing.
    The two options are the two values seen on the car; the changed bits are labelled with the setting's name."""
    if option.get("status") != "learned":
        raise ValueError("only a learned option becomes a learned pack")
    if not software_version or software_version == "*":
        raise ValueError("a learned pack needs the module's software version (0xF195) read on the car")
    labels = {f"{b['byte']}:{bit}": [option["title_ar"], option["title_en"]] for b in option["bytes"] for bit in b["bits"]}
    cap = {"id": option["id"], "kind": "coding", "title_ar": option["title_ar"], "title_en": option["title_en"],
           "module_id": option["module_id"], "tx_id": option["tx_id"], "rx_id": option["rx_id"],
           "software_version": software_version, "session_type": "0x03", "identifier": f"0x{option['identifier']}",
           "options": {"before": option["values"]["before"], "after": option["values"]["after"]},
           "bit_labels": labels, "requires_security_access": False, "restore_supported": True,
           "hardware_verified": False, "simulation_only": True, "bit_editable": False, "reset_after_write": False}
    return {"schema": "autoguard_coding_pack_v1", "name": f"Learned on the owner's car: {option['title_en']}",
            "source": f"learned on the owner's car {option['learned_at']}: {option['evidence']}",
            "license": "the owner's own car, local use only", "capabilities": [cap]}
