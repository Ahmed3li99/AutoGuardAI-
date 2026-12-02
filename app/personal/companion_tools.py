"""Companion Specialist Tools Hub: advisor, pre-flight COM-port release, and Before/After audit.

Keeps AutoGuardAI as the safety supervisor, pre-flight validator, and audit ledger while
specialized closed/proprietary external tools (FORScan, BimmerCode, VCDS, KDS, GTS+, ddt4all)
run separately on the user's machine without embedding proprietary code or keys.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from . import session_log
from .coding_bytes import diff_bytes, hex_to_bytes, parse_abt_file
from .uds_client import UdsTransport, probe_uds_adapter, scan_modules_uds


@dataclass(frozen=True)
class CompanionTool:
    id: str
    brands: tuple[str, ...]
    brand_label_ar: str
    brand_label_en: str
    tool_name: str
    adapter_ar: str
    adapter_en: str
    warning_ar: str
    warning_en: str
    url: str
    default_win_paths: tuple[str, ...] = ()
    license_note: str = "External standalone tool (not bundled)"


COMPANION_CATALOG: tuple[CompanionTool, ...] = (
    CompanionTool(
        id="forscan",
        brands=("ford", "lincoln", "mazda", "mercury", "فورد", "مازدا"),
        brand_label_ar="Ford / Mazda / Lincoln",
        brand_label_en="Ford / Mazda / Lincoln",
        tool_name="FORScan",
        adapter_ar="OBDLink EX أو vLinker FS (STN2120 مع تبديل HS/MS-CAN تلقائي)",
        adapter_en="OBDLink EX or vLinker FS (STN2120 with auto HS/MS-CAN)",
        warning_ar="احفظ ملف .abt الأصلي قبل أي تعديل، وتجنب محولات ELM327 المقلدة.",
        warning_en="Save the original .abt As-Built backup before editing; avoid ELM327 clones.",
        url="https://forscan.org/download.html",
        default_win_paths=(
            r"C:\Program Files (x86)\FORScan\FORScan.exe",
            r"C:\Program Files\FORScan\FORScan.exe",
        ),
    ),
    CompanionTool(
        id="bimmercode",
        brands=("bmw", "mini", "supra", "بي ام", "ميني"),
        brand_label_ar="BMW / MINI",
        brand_label_en="BMW / MINI",
        tool_name="BimmerCode",
        adapter_ar="كابل ENET أو محول OBDLink CX / MX+",
        adapter_en="ENET cable or OBDLink CX / MX+",
        warning_ar="تأكد من ثبات البطارية > 12.0V ولا تفصل المحول أثناء الكتابة.",
        warning_en="Ensure battery > 12.0V and never unplug during coding.",
        url="https://bimmercode.app/",
    ),
    CompanionTool(
        id="vcds",
        brands=("vw", "volkswagen", "audi", "skoda", "seat", "فولكس", "اودي", "سكودا"),
        brand_label_ar="VW / Audi / Skoda / SEAT (VAG)",
        brand_label_en="VW / Audi / Skoda / SEAT (VAG)",
        tool_name="VCDS / OBDeleven",
        adapter_ar="Ross-Tech HEX-V2 / HEX-NET أو OBDeleven",
        adapter_en="Ross-Tech HEX-V2 / HEX-NET or OBDeleven",
        warning_ar="الموديلات الحديثة (MQB Evo/MEB) محمية بـ SFD؛ انسخ سلسلة Long Coding قبل التغيير.",
        warning_en="Newer MQB Evo/MEB ECUs enforce SFD; save the Long Coding string before changing.",
        url="https://www.ross-tech.com/vcds/download/current.php",
        default_win_paths=(
            r"C:\Ross-Tech\VCDS\VCDS.exe",
            r"C:\Program Files (x86)\Ross-Tech\VCDS\VCDS.exe",
        ),
    ),
    CompanionTool(
        id="kds",
        brands=("kia", "hyundai", "genesis", "كيا", "هيونداي"),
        brand_label_ar="Kia / Hyundai / Genesis",
        brand_label_en="Kia / Hyundai / Genesis",
        tool_name="Kia KDS 2.0 / Hyundai GDS Smart",
        adapter_ar="VCI II / J2534 معتمد + نشرة TSB مطابقة",
        adapter_en="Authorized VCI II / J2534 + matching OEM TSB code",
        warning_ar="موديلات 2018+ ذات بوابة ICU قد تحجب تعديل العداد عبر OBD-II وتحتاج C-CAN/E-CAN؛ امسح الأعطال أولًا.",
        warning_en="2018+ ICU-gated models may block cluster coding via OBD-II (require C-CAN/E-CAN); clear active DTCs first.",
        url="https://www.kia-hotline.com/",
    ),
    CompanionTool(
        id="toyota_gts",
        brands=("toyota", "lexus", "تويوتا", "لكزس"),
        brand_label_ar="Toyota / Lexus",
        brand_label_en="Toyota / Lexus",
        tool_name="Toyota GTS+ / Techstream",
        adapter_ar="TIS VIM معتمد / Mongoose-Plus MFC3 (J2534)",
        adapter_en="Approved TIS VIM / Mongoose-Plus MFC3 (J2534)",
        warning_ar="افحص إعدادات المالك [A]/[B] من شاشة السيارة أولًا؛ خيارات [C] فقط تحتاج GTS+ واشتراك TIS.",
        warning_en="Check owner menus [A]/[B] first; only [C] dealer items require GTS+ with a TIS subscription.",
        url="https://techinfo.toyota.com/",
        default_win_paths=(
            r"C:\Program Files (x86)\Toyota Diagnostics\Techstream\bin\MainMenu.exe",
            r"C:\Program Files\Toyota Diagnostics\GTS+\GTS.exe",
        ),
    ),
    CompanionTool(
        id="ddt4all",
        brands=("renault", "dacia", "nissan", "رينو", "نيسان"),
        brand_label_ar="Renault / Dacia / Nissan",
        brand_label_en="Renault / Dacia / Nissan",
        tool_name="ddt4all (GPL-3.0)",
        adapter_ar="OBDLink SX/EX أو ELS27 أو ELM327 أصلي",
        adapter_en="OBDLink SX/EX, ELS27, or genuine ELM327",
        warning_ar="يتطلب قاعدة ecu.zip خارجية؛ استخدم وضع القراءة قبل أي تعديل في وضع الخبير.",
        warning_en="Requires external ecu.zip DDT2000 database; use safe read mode before expert writes.",
        url="https://github.com/cedricp/ddt4all",
        license_note="GPL-3.0 external companion project",
    ),
)


def recommend_companion_tool(make: str) -> CompanionTool | None:
    """Return the matching specialist companion tool for a vehicle make."""
    needle = make.strip().casefold()
    if not needle:
        return None
    for tool in COMPANION_CATALOG:
        if any(b in needle or needle in b for b in tool.brands):
            return tool
    return None


def detect_installed_executable(tool: CompanionTool, custom_path: str | Path | None = None) -> Path | None:
    """Locate an already-installed external companion tool executable without bundling or launching it."""
    if custom_path:
        p = Path(custom_path)
        if p.is_file():
            return p
    for raw in tool.default_win_paths:
        p = Path(raw)
        if p.is_file():
            return p
    if os.name == "nt":
        exe_names = [Path(raw).name for raw in tool.default_win_paths if raw]
        local_programs = Path(os.environ["LOCALAPPDATA"]) / "Programs" if os.environ.get("LOCALAPPDATA") else None
        extra_dirs = [
            local_programs,
            Path.home() / "Desktop",
            Path.home() / "Downloads",
            Path(r"C:\Tools"),
        ]
        for folder in extra_dirs:
            if folder is None or not folder.is_dir():
                continue
            for exe_name in exe_names:
                direct = folder / exe_name
                if direct.is_file():
                    return direct
                sub = folder / Path(exe_name).stem / exe_name
                if sub.is_file():
                    return sub
    return None


def run_preflight_and_release_port(transport: UdsTransport) -> dict:
    """Run read-only pre-flight probe + ECU/DTC baseline snapshot and close transport so external tools can open the COM port."""
    probe = probe_uds_adapter(transport)
    inv = scan_modules_uds(transport, include_dtcs=True)
    # scan_modules_uds uses `with UdsClient(transport):` which guarantees transport.close() on exit
    dtcs_by_mod: dict[str, list[str]] = {}
    for mod_id, md in inv.get("module_details", {}).items():
        if md.get("dtc_status") == "ok":
            dtcs_by_mod[mod_id] = [d["code"] for d in md.get("dtcs", [])]
    return {
        "probe": probe,
        "inventory": inv,
        "baseline_dtcs": dtcs_by_mod,
        "voltage_v": probe.get("voltage_v"),
        "voltage_ok": probe.get("voltage_ok"),
        "port_released": True,
    }


def compare_before_after_abt(
    before_path: Path,
    after_path: Path,
    *,
    tool_id: str = "forscan",
    log_db=None,
    session_id: str = "companion_audit",
) -> dict:
    """Diff Before vs After Ford As-Built (.abt) files and optionally log an auditable receipt."""
    before_parsed = parse_abt_file(before_path)
    after_parsed = parse_abt_file(after_path)
    before_map = {b["address"]: b for b in before_parsed["blocks"]}
    after_map = {b["address"]: b for b in after_parsed["blocks"]}
    all_addrs = sorted(set(before_map) | set(after_map))

    changed_blocks: list[dict] = []
    for addr in all_addrs:
        b1 = before_map.get(addr)
        b2 = after_map.get(addr)
        if b1 is None or b2 is None:
            changed_blocks.append({
                "address": addr,
                "before_hex": b1["data_hex"] if b1 else "missing",
                "after_hex": b2["data_hex"] if b2 else "missing",
                "byte_diff": [],
            })
            continue
        if b1["data_hex"] != b2["data_hex"]:
            diffs = diff_bytes(hex_to_bytes(b1["data_hex"]), hex_to_bytes(b2["data_hex"]))
            changed_blocks.append({
                "address": addr,
                "before_hex": b1["data_hex"],
                "after_hex": b2["data_hex"],
                "checksum_ok_before": b1["checksum_ok"],
                "checksum_ok_after": b2["checksum_ok"],
                "byte_diff": diffs,
            })

    if log_db is not None and changed_blocks:
        summary_before = "; ".join(f"{c['address']}={c['before_hex']}" for c in changed_blocks[:5])
        summary_after = "; ".join(f"{c['address']}={c['after_hex']}" for c in changed_blocks[:5])
        session_log.import_event(log_db, {
            "session_id": session_id,
            "request_id": f"companion:{tool_id}:{uuid4().hex}",
            "action": "apply",
            "feature": changed_blocks[0]["address"],
            "before_value": summary_before,
            "after_value": summary_after,
            "write_status": "ok",
            "readback_value": summary_after,
            "readback_status": "ok",
            "behavior_status": "untested",
            "behavior_note": f"Imported {tool_id} .abt diff ({len(changed_blocks)} block(s) changed).",
            "origin": f"companion_tool:{tool_id}",
        })

    return {
        "tool_id": tool_id,
        "before_file": before_path.name,
        "after_file": after_path.name,
        "before_checksums_ok": before_parsed["all_checksums_ok"],
        "after_checksums_ok": after_parsed["all_checksums_ok"],
        "changed_count": len(changed_blocks),
        "changed_blocks": changed_blocks,
    }


def audit_post_change_dtcs(transport: UdsTransport, baseline_snapshot: dict) -> dict:
    """Re-scan ECUs read-only after an external tool run and report any newly introduced DTCs."""
    post_inv = scan_modules_uds(transport, include_dtcs=True)
    before_dtcs: dict[str, list[str]] = baseline_snapshot.get("baseline_dtcs") or {}
    new_dtcs: dict[str, list[str]] = {}
    failed_reads = sorted(set(before_dtcs) - set(post_inv.get("module_details", {})))
    compared = 0

    for mod_id, md in post_inv.get("module_details", {}).items():
        if md.get("dtc_status") == "failed" or (mod_id in before_dtcs and md.get("dtc_status") != "ok"):
            failed_reads.append(mod_id)
            continue
        if md.get("dtc_status") != "ok":
            continue
        if mod_id not in before_dtcs:
            failed_reads.append(mod_id)
            continue
        compared += 1
        now_codes = [d["code"] for d in md.get("dtcs", [])]
        prev_codes = set(before_dtcs.get(mod_id, []))
        added = [c for c in now_codes if c not in prev_codes]
        if added:
            new_dtcs[mod_id] = added

    return {
        "inventory": post_inv,
        "new_dtcs": new_dtcs,
        "failed_dtc_reads": failed_reads,
        "compared_modules": compared,
        "clean": bool(compared) and not new_dtcs and not failed_reads,
    }
