"""Verified Coding Pack loader, read-only 0x22 DID discovery sweep, and public DID presets.

Allows AutoGuard UDS Pro to execute real-vehicle coding capabilities from verified external
JSON packs (with explicit source, license, software matching, and optional 0x27 provider)
without fabricating unverified OEM bytes or security keys in source code.

A pack never makes itself live: every parsed capability is simulation-only. One becomes usable
on a real car only through an entry in the live approvals file that names the pack's exact
SHA-256, the capability id, its module and its software version. The owner (or the independent
reviewer) adds that entry after reading the pack's source and the capability's DID and values.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .coding_bytes import bytes_to_hex, hex_to_bytes
from .coding_executor import LIVE_KINDS, CapabilitySpec
from .uds_client import UdsClient, UdsNegativeResponse, UdsTransport, UdsTransportError, standard_obd_targets

LIVE_APPROVALS_SCHEMA = "autoguard_live_coding_approvals_v1"
LIVE_APPROVALS_RULE = (
    "A pack capability may write to a real car only when an entry here names its pack's exact "
    "SHA-256, its id, its module and its software version. Only the owner or the independent "
    "reviewer adds entries, after reading the pack's source and the capability's DID and values."
)
APPROVERS = ("owner", "codex")

# Verified read-only DID presets documented publicly in ISO-14229 Annex C and Ford/CyanLabs APIM/BCM references.
PUBLIC_READONLY_DID_SETS: tuple[dict[str, Any], ...] = (
    {
        "id": "iso_standard_id",
        "title_ar": "معرفات ISO-14229 القياسية (0xF180..0xF19F)",
        "title_en": "ISO-14229 Standard ID DIDs (0xF180..0xF19F)",
        "start_did": 0xF180,
        "end_did": 0xF19F,
        "source": "ISO 14229-1 Annex C",
    },
    {
        "id": "ford_apim_direct_config",
        "title_ar": "معرفات التكوين المباشر Ford/Mazda (0xDE00..0xDE0F)",
        "title_en": "Ford/Mazda Direct Config DIDs (0xDE00..0xDE0F)",
        "start_did": 0xDE00,
        "end_did": 0xDE0F,
        "source": "community.cyanlabs.net (APIM/BCM DE00-DE06)",
    },
    {
        "id": "body_variant_probe",
        "title_ar": "نطاق تكوين وحدات الهيكل الشائع (0x0100..0x011F)",
        "title_en": "Common Body Variant DID Range (0x0100..0x011F)",
        "start_did": 0x0100,
        "end_did": 0x011F,
        "source": "Read-only 0x22 discovery range",
    },
)


def _parse_int_hex(value: object, field: str) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str):
        clean = value.strip().upper().removeprefix("0X")
        if re.fullmatch(r"[0-9A-F]+", clean):
            return int(clean, 16)
    raise ValueError(f"قيمة Hex/رقم غير صالحة في الحقل {field}: {value!r}")


def parse_coding_pack(raw: object) -> tuple[dict, list[CapabilitySpec]]:
    """Validate an external autoguard_coding_pack_v1 JSON payload into CapabilitySpecs."""
    if not isinstance(raw, dict):
        raise ValueError("ملف حزمة التكويد يجب أن يكون كائن JSON.")
    if raw.get("schema") != "autoguard_coding_pack_v1":
        raise ValueError("حزمة التكويد يجب أن تحمل الحقل schema='autoguard_coding_pack_v1'.")
    pack_source = str(raw.get("source") or "").strip()
    pack_license = str(raw.get("license") or "").strip()
    if not pack_source or not pack_license:
        raise ValueError("حزمة التكويد يجب أن توثق الحقلين source و license بوضوح.")

    caps_raw = raw.get("capabilities")
    if not isinstance(caps_raw, list) or not caps_raw:
        raise ValueError("حزمة التكويد يجب أن تحتوي على مصفوفة capabilities غير فارغة.")

    specs: list[CapabilitySpec] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(caps_raw):
        if not isinstance(item, dict):
            raise ValueError(f"عنصر القدرة رقم {idx} غير صالح.")
        cid = str(item.get("id") or "").strip()
        if not cid or cid in seen_ids:
            raise ValueError(f"معرف القدرة مفقود أو مكرر في العنصر رقم {idx}: {cid!r}")
        seen_ids.add(cid)

        options_raw = item.get("options")
        if not isinstance(options_raw, dict) or not options_raw:
            raise ValueError(f"القدرة {cid} يجب أن تحتوي على options غير فارغة.")
        options = {str(k): (hex_to_bytes(v) if isinstance(v, str) and v.strip() else b"") for k, v in options_raw.items()}

        bit_labels: dict[tuple[int, int], tuple[str, str]] = {}
        raw_bits = item.get("bit_labels") or {}
        if isinstance(raw_bits, dict):
            for coord, desc in raw_bits.items():
                if not isinstance(coord, str) or ":" not in coord:
                    continue
                b_str, bit_str = coord.split(":", 1)
                b_idx, bit_idx = int(b_str.strip()), int(bit_str.strip())
                if isinstance(desc, list) and len(desc) >= 2:
                    bit_labels[(b_idx, bit_idx)] = (str(desc[0]), str(desc[1]))
                elif isinstance(desc, str):
                    bit_labels[(b_idx, bit_idx)] = (desc, desc)

        sec_params = item.get("security_parameters") if isinstance(item.get("security_parameters"), dict) else {}

        specs.append(CapabilitySpec(
            id=cid,
            kind=str(item.get("kind") or "coding"),
            title_ar=str(item.get("title_ar") or item.get("title") or cid),
            title_en=str(item.get("title_en") or item.get("title") or cid),
            module_id=str(item.get("module_id") or "").strip().upper(),
            tx_id=str(item.get("tx_id") or "").strip().upper().removeprefix("0X"),
            rx_id=str(item.get("rx_id") or "").strip().upper().removeprefix("0X"),
            software_version=str(item.get("software_version") or "*").strip(),
            session_type=_parse_int_hex(item.get("session_type", 0x03), f"{cid}.session_type"),
            identifier=_parse_int_hex(item.get("identifier"), f"{cid}.identifier"),
            options=options,
            source=str(item.get("source") or pack_source),
            restore_supported=bool(item.get("restore_supported", True)),
            requires_security_access=bool(item.get("requires_security_access", False)),
            simulation_only=True,
            bit_editable=bool(item.get("bit_editable", False)),
            reset_after_write=bool(item.get("reset_after_write", False)),
            bit_labels=bit_labels,
            security_level=_parse_int_hex(item.get("security_level", 0x01), f"{cid}.security_level"),
            security_provider=str(item.get("security_provider")).strip() if item.get("security_provider") else None,
            security_ecu_name=str(item.get("security_ecu_name")).strip() if item.get("security_ecu_name") else None,
            security_parameters=sec_params,
        ))

    meta = {
        "name": str(raw.get("name") or pack_source),
        "make": str(raw.get("make") or ""),
        "model": str(raw.get("model") or ""),
        "source": pack_source,
        "license": pack_license,
        "count": len(specs),
    }
    return meta, specs


def install_coding_pack(source_path: Path, packs_dir: Path) -> tuple[Path, dict, list[CapabilitySpec]]:
    """Validate and install a verified coding pack JSON file under AutoGuard's packs folder."""
    raw_bytes = source_path.read_bytes()
    raw = json.loads(raw_bytes.decode("utf-8-sig"))
    meta, specs = parse_coding_pack(raw)
    packs_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw_bytes).hexdigest()[:10]
    safe_stem = re.sub(r"[^A-Za-z0-9_-]", "_", source_path.stem)
    dest = packs_dir / f"pack_{safe_stem}_{digest}.json"
    dest.write_bytes(raw_bytes)
    meta["sha256"] = hashlib.sha256(raw_bytes).hexdigest()
    meta["path"] = str(dest)
    return dest, meta, specs


def load_installed_packs(packs_dir: Path) -> list[CapabilitySpec]:
    """Load all validated CapabilitySpecs from installed pack_*.json files.

    Each spec carries the SHA-256 of the exact file it came from, which a live approval must name.
    """
    if not packs_dir.is_dir():
        return []
    out: list[CapabilitySpec] = []
    seen: set[str] = set()
    for p in sorted(packs_dir.glob("pack_*.json")):
        try:
            raw_bytes = p.read_bytes()
            _, specs = parse_coding_pack(json.loads(raw_bytes.decode("utf-8-sig")))
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        digest = hashlib.sha256(raw_bytes).hexdigest()
        for spec in specs:
            if spec.id not in seen:
                seen.add(spec.id)
                out.append(replace(spec, pack_sha256=digest))
    return out


def live_scan_targets(specs: list[CapabilitySpec]) -> tuple[dict[str, str], ...]:
    """Standard OBD addresses plus the module addresses that installed packs document.

    On a real car an address alone cannot name a module, so only a pack (a documented source)
    adds a named address; the scan then reads that module's identity, still read-only.
    """
    by_rx = {target["rx_id"]: target for target in standard_obd_targets()}
    for spec in specs:
        rx = spec.rx_id.strip().upper()
        by_rx[rx] = {
            "module_id": spec.module_id,
            "name": f"{spec.module_id} (address from an installed pack)",
            "tx_id": spec.tx_id.strip().upper(),
            "rx_id": rx,
            "bus": "CAN",
        }
    return tuple(by_rx.values())


def load_live_approvals(*paths: Path) -> list[dict]:
    """Approval entries from the given files; a missing or unreadable file approves nothing."""
    entries: list[dict] = []
    for path in paths:
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(raw, dict) and raw.get("schema") == LIVE_APPROVALS_SCHEMA:
            entries.extend(e for e in raw.get("approvals") or [] if isinstance(e, dict))
    return entries


def _approval_key(spec: CapabilitySpec) -> tuple[str, str, str, str]:
    return (spec.pack_sha256, spec.id, spec.module_id, spec.software_version)


def approval_problem(spec: CapabilitySpec) -> str | None:
    """Why this capability cannot be approved for a real car, or None when it can."""
    if not spec.pack_sha256:
        return "الوظيفة دي مش من حزمة متثبتة، فمينفعش تتعتمد للعربية."
    if spec.kind not in LIVE_KINDS:
        return "على العربية متاح التكويد الدائم بس (0x2E)، لأن له نسخة احتياطية واسترجاع."
    if spec.software_version == "*":
        return "الحزمة لازم تحدد إصدار برنامج الوحدة بالظبط، مش أي إصدار."
    if not spec.restore_supported:
        return "الوظيفة دي من غير استرجاع، فمش هتتعتمد للعربية."
    return None


def live_capabilities(specs: list[CapabilitySpec], approvals: list[dict]) -> list[CapabilitySpec]:
    """The pack capabilities approved for a real car, released from simulation-only."""
    approved = {
        (e.get("pack_sha256"), e.get("capability_id"), e.get("module_id"), e.get("software_version"))
        for e in approvals
    }
    return [
        replace(spec, simulation_only=False)
        for spec in specs
        if approval_problem(spec) is None and _approval_key(spec) in approved
    ]


def approve_for_live(
    path: Path,
    spec: CapabilitySpec,
    *,
    approved_by: str,
    evidence: str,
    now: datetime | None = None,
) -> dict:
    """Record that the owner or the reviewer approved this exact capability for a real car."""
    problem = approval_problem(spec)
    if problem:
        raise ValueError(problem)
    if approved_by not in APPROVERS:
        raise ValueError("الاعتماد للمالك أو للمراجع المستقل بس.")
    path = Path(path)
    data: dict = {"schema": LIVE_APPROVALS_SCHEMA, "rule": LIVE_APPROVALS_RULE, "approvals": []}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("schema") != LIVE_APPROVALS_SCHEMA:
            raise ValueError(f"ملف الاعتمادات مش بالشكل المتوقع: {path}")
        data.setdefault("approvals", [])
    for entry in data["approvals"]:
        key = (entry.get("pack_sha256"), entry.get("capability_id"), entry.get("module_id"), entry.get("software_version"))
        if key == _approval_key(spec):
            return entry
    entry = {
        "pack_sha256": spec.pack_sha256,
        "capability_id": spec.id,
        "module_id": spec.module_id,
        "software_version": spec.software_version,
        "identifier": f"0x{spec.identifier:04X}",
        "options": {name: bytes_to_hex(value) for name, value in spec.options.items()},
        "source": spec.source,
        "approved_by": approved_by,
        "approved_at": (now or datetime.now(UTC)).isoformat(timespec="seconds"),
        "evidence": evidence,
    }
    data["approvals"].append(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return entry


def export_pack_template(out_path: Path) -> Path:
    """Export an annotated autoguard_coding_pack_v1 template for verified OEM/community DID tables."""
    template = {
        "schema": "autoguard_coding_pack_v1",
        "name": "Verified Vehicle Coding Pack Template",
        "make": "Ford",
        "model": "Example",
        "source": "https://cyanlabs.net/asbuilt-db/ or OEM Service Bulletin",
        "license": "Verified technician/community reference",
        "capabilities": [
            {
                "id": "example_bcm_config_de00",
                "kind": "coding",
                "title_ar": "مثال موثق: تعديل تكوين BCM (0xDE00)",
                "title_en": "Verified Example: BCM Config (0xDE00)",
                "module_id": "BCM",
                "tx_id": "726",
                "rx_id": "72E",
                "software_version": "*",
                "session_type": "0x03",
                "identifier": "0xDE00",
                "options": {
                    "original": "07 48 00 19",
                    "enable_bit": "07 49 00 19",
                },
                "bit_labels": {
                    "1:0": ["مثال بت التعديل", "Example coding bit"],
                },
                "requires_security_access": False,
                "security_level": "0x01",
                "security_provider": "",
                "security_parameters": {},
                "hardware_verified": False,
                "simulation_only": True,
                "bit_editable": True,
                "reset_after_write": True,
            }
        ],
    }
    out_path.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def discover_supported_dids(
    transport: UdsTransport,
    tx_id: str,
    rx_id: str,
    start_did: int,
    end_did: int,
    *,
    max_probes: int = 64,
    trace_hook=None,
) -> list[dict]:
    """Strictly read-only 0x22 DID sweep over a bounded range on one ECU."""
    if start_did > end_did or (end_did - start_did + 1) > max_probes:
        raise ValueError(f"نطاق الفحص يجب ألا يتجاوز {max_probes} معرفًا في المرة الواحدة.")
    found: list[dict] = []
    with UdsClient(transport, trace_hook=trace_hook) as client:
        client.target(tx_id, rx_id)
        for did in range(start_did, end_did + 1):
            try:
                raw = client.read_did(did)
            except (UdsNegativeResponse, UdsTransportError):
                continue
            ascii_txt = "".join(ch if 32 <= ord(ch) <= 126 else "." for ch in raw.decode("ascii", errors="replace")).strip(".")
            found.append({
                "did": f"0x{did:04X}",
                "did_int": did,
                "length": len(raw),
                "hex": bytes_to_hex(raw),
                "ascii": ascii_txt or "—",
                "raw": raw,
            })
    return found
