"""Verified Coding Pack loader, read-only 0x22 DID discovery sweep, and public DID presets.

Allows AutoGuard UDS Pro to execute real-vehicle coding capabilities from verified external
JSON packs (with explicit source, license, software matching, and optional 0x27 provider)
without fabricating unverified OEM bytes or security keys in source code.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .coding_bytes import bytes_to_hex, hex_to_bytes
from .coding_executor import CapabilitySpec
from .uds_client import UdsClient, UdsNegativeResponse, UdsTransport, UdsTransportError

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
    """Load all validated CapabilitySpecs from installed pack_*.json files."""
    if not packs_dir.is_dir():
        return []
    out: list[CapabilitySpec] = []
    seen: set[str] = set()
    for p in sorted(packs_dir.glob("pack_*.json")):
        try:
            raw = json.loads(p.read_text(encoding="utf-8-sig"))
            _, specs = parse_coding_pack(raw)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        for spec in specs:
            if spec.id not in seen:
                seen.add(spec.id)
                out.append(spec)
    return out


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
