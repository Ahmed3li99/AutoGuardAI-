"""Byte/Bit Long Coding decoder, Ford As-Built (.abt) inspector, and automatic ECU backup snapshots.

Provides tools inspired by VCDS Long Coding Helper, FORScan .abt backups, and BimmerCode
timestamped per-ECU snapshots without inventing proprietary OEM coding tables.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

_ABT_LINE_RE = re.compile(
    r"^\s*([0-9A-Fa-f]{3})-([0-9A-Fa-f]{2})-([0-9A-Fa-f]{2})\s+([0-9A-Fa-f\s]+?)(?:;.*)?$"
)


def hex_to_bytes(hex_text: str) -> bytes:
    """Parse space/colon/dash-separated hex string into bytes."""
    clean = re.sub(r"[\s:_-]+", "", hex_text.strip())
    if not clean or len(clean) % 2 != 0 or not re.fullmatch(r"[0-9A-Fa-f]+", clean):
        raise ValueError(f"سلسلة Hex غير صالحة: {hex_text!r}")
    return bytes.fromhex(clean)


def bytes_to_hex(data: bytes, sep: str = " ") -> str:
    """Format bytes as uppercase spaced hex."""
    return sep.join(f"{b:02X}" for b in data)


def byte_bit_matrix(
    data: bytes,
    bit_labels: dict[tuple[int, int], tuple[str, str]] | None = None,
) -> list[dict]:
    """Build a VCDS-style Byte 00..N / Bit 7..0 inspection matrix."""
    labels = bit_labels or {}
    rows: list[dict] = []
    for byte_idx, val in enumerate(data):
        bits = []
        for bit_idx in range(7, -1, -1):
            is_on = bool((val >> bit_idx) & 1)
            ar_desc, en_desc = labels.get((byte_idx, bit_idx), ("", ""))
            bits.append({
                "bit": bit_idx,
                "mask": f"0x{1 << bit_idx:02X}",
                "enabled": is_on,
                "label_ar": ar_desc,
                "label_en": en_desc,
            })
        rows.append({
            "byte": byte_idx,
            "hex": f"{val:02X}",
            "binary": f"{val:08b}",
            "dec": val,
            "bits": bits,
        })
    return rows


def toggle_bit(data: bytes, byte_idx: int, bit_idx: int, enabled: bool) -> bytes:
    """Return a new byte sequence with one bit (0..7) set or cleared."""
    if not 0 <= byte_idx < len(data):
        raise IndexError(f"رقم البايت خارج النطاق: {byte_idx}")
    if not 0 <= bit_idx <= 7:
        raise ValueError(f"رقم البت يجب أن يكون بين 0 و 7: {bit_idx}")
    buf = bytearray(data)
    if enabled:
        buf[byte_idx] |= 1 << bit_idx
    else:
        buf[byte_idx] &= ~(1 << bit_idx)
    return bytes(buf)


def diff_bytes(before: bytes, after: bytes) -> list[dict]:
    """Compute byte-by-byte and bit-by-bit differences between two coding payloads."""
    max_len = max(len(before), len(after))
    changes: list[dict] = []
    for idx in range(max_len):
        b_old = before[idx] if idx < len(before) else None
        b_new = after[idx] if idx < len(after) else None
        if b_old == b_new:
            continue
        changed_bits: list[dict] = []
        if b_old is not None and b_new is not None:
            xor = b_old ^ b_new
            for bit in range(7, -1, -1):
                if (xor >> bit) & 1:
                    changed_bits.append({
                        "bit": bit,
                        "before": (b_old >> bit) & 1,
                        "after": (b_new >> bit) & 1,
                    })
        changes.append({
            "byte": idx,
            "before_hex": f"{b_old:02X}" if b_old is not None else "—",
            "after_hex": f"{b_new:02X}" if b_new is not None else "—",
            "before_bin": f"{b_old:08b}" if b_old is not None else "—",
            "after_bin": f"{b_new:08b}" if b_new is not None else "—",
            "changed_bits": changed_bits,
        })
    return changes


def ford_abt_checksum(block_addr: str, g1: str, g2: str, data_bytes: bytes) -> int:
    """Compute standard 8-bit sum modulo 256 for a Ford As-Built (.abt) block line.

    Reference example: 7D0-01-01 2A2A 0502 2054 -> 07+D0+01+01+2A+2A+05+02+20 = 0x154 -> 0x54.
    """
    addr_val = int(block_addr, 16)
    hi = (addr_val >> 8) & 0xFF
    lo = addr_val & 0xFF
    total = hi + lo + int(g1, 16) + int(g2, 16) + sum(data_bytes)
    return total & 0xFF


def parse_abt_file(path: Path) -> dict:
    """Read-only parser and checksum verifier for FORScan / Ford As-Built (.abt) files."""
    text = path.read_text(encoding="utf-8-sig")
    current_section = "DEFAULT"
    blocks: list[dict] = []
    for line_no, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith((";", "#")):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            current_section = stripped[1:-1].strip() or "DEFAULT"
            continue
        m = _ABT_LINE_RE.match(stripped)
        if not m:
            raise ValueError(f"سطر .abt غير صالح في السطر {line_no}: {stripped}")
        addr, g1, g2, payload_raw = m.groups()
        all_bytes = hex_to_bytes(payload_raw)
        if len(all_bytes) < 2:
            raise ValueError(f"سطر .abt قصير جدًا في السطر {line_no}")
        data_only = all_bytes[:-1]
        file_cs = all_bytes[-1]
        expected_cs = ford_abt_checksum(addr, g1, g2, data_only)
        blocks.append({
            "section": current_section,
            "address": f"{addr.upper()}-{g1.upper()}-{g2.upper()}",
            "module_addr": f"0x{addr.upper()}",
            "data_hex": bytes_to_hex(data_only),
            "checksum_hex": f"{file_cs:02X}",
            "expected_checksum_hex": f"{expected_cs:02X}",
            "checksum_ok": file_cs == expected_cs,
            "raw_bytes_hex": bytes_to_hex(all_bytes),
        })
    if not blocks:
        raise ValueError("ملف .abt لا يحتوي على أي أسطر بيانات صالحة.")
    return {
        "format": "ford_abt_v1",
        "read_only": True,
        "file": path.name,
        "block_count": len(blocks),
        "all_checksums_ok": all(b["checksum_ok"] for b in blocks),
        "blocks": blocks,
    }


def save_backup_snapshot(
    backup_dir: Path,
    *,
    module_id: str,
    tx_id: str,
    rx_id: str,
    software_version: str | None,
    did: int,
    original_bytes: bytes,
    requested_bytes: bytes,
    capability_id: str,
    origin: str,
    identity_fingerprint: str = "",
) -> Path:
    """Persist an automatic BimmerCode-style timestamped pre-write ECU backup snapshot.

    ``identity_fingerprint`` is a short hash of the module's identity reads (see
    coding_executor.identity_fingerprint), so a backup can be matched to its module without
    storing the VIN or the serial number.
    """
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc)
    stamp = ts.strftime("%Y%m%dT%H%M%SZ")
    safe_mod = re.sub(r"[^A-Za-z0-9_-]", "_", module_id)
    out = backup_dir / f"{stamp}_{safe_mod}_0x{did:04X}.json"
    idx = 1
    while out.exists():
        out = backup_dir / f"{stamp}_{idx}_{safe_mod}_0x{did:04X}.json"
        idx += 1
    payload = {
        "schema": "autoguard_ecu_backup_v1",
        "created_utc": ts.isoformat(),
        "origin": origin,
        "module_id": module_id,
        "tx_id": tx_id,
        "rx_id": rx_id,
        "software_version": software_version,
        "capability_id": capability_id,
        "identity_fingerprint": identity_fingerprint,
        "did": f"0x{did:04X}",
        "original_hex": bytes_to_hex(original_bytes),
        "requested_hex": bytes_to_hex(requested_bytes),
        "diff": diff_bytes(original_bytes, requested_bytes),
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def list_backup_snapshots(backup_dir: Path) -> list[dict]:
    """List saved ECU pre-write backup snapshots newest-first."""
    if not backup_dir.is_dir():
        return []
    snapshots: list[dict] = []
    for path in sorted(backup_dir.glob("*.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("schema") == "autoguard_ecu_backup_v1":
            snapshots.append({**data, "path": str(path), "filename": path.name})
    return snapshots
