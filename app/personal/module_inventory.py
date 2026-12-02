"""Offline read-only multi-module inventory reader and validator.

Parses exported multi-ECU / multi-module inventory JSON files, enforces field types
and unique module/capability identifiers, and refuses any write or coding commands.
"""
from __future__ import annotations

import json
from pathlib import Path

MODULE_STATUSES = ("ok", "unsupported", "no_reply", "failed")
ALLOWED_CAPABILITY_KINDS = ("read", "identify", "owner_setting", "unknown")
FORBIDDEN_COMMAND_KEYS = ("command", "tx_bytes", "write_command", "coding_bytes", "uds_write")
FORBIDDEN_CAPABILITY_KINDS = ("write", "coding", "clear_dtc", "flash", "adaptation", "actuator")


def _require_str(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"الحقل {field} يجب أن يكون نصًا غير فارغ.")
    return value.strip()


def _optional_str(value: object, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"الحقل {field} يجب أن يكون نصًا أو None.")
    stripped = value.strip()
    return stripped or None


def _reject_write_payload(obj: dict, where: str) -> None:
    for key in FORBIDDEN_COMMAND_KEYS:
        if key in obj and obj[key] is not None:
            raise ValueError(f"ممنوع وجود أوامر كتابة/إرسال ({key}) داخل {where}.")


def parse_inventory(payload: object) -> dict:
    """Validate an offline multi-module inventory structure without issuing any commands."""
    if not isinstance(payload, dict):
        raise ValueError("ملف جرد الوحدات يجب أن يكون كائن JSON.")
    _reject_write_payload(payload, "الجذر")
    if payload.get("read_only") is False:
        raise ValueError("قارئ الجرد مخصص للقراءة فقط (read_only لا يجوز أن تكون false).")
    if "read_only" in payload and type(payload["read_only"]) is not bool:
        raise ValueError("الحقل read_only يجب أن يكون منطقيًا (bool).")

    vehicle = payload.get("vehicle") or {}
    if not isinstance(vehicle, dict):
        raise ValueError("الحقل vehicle يجب أن يكون كائنًا.")
    if "year" in vehicle and vehicle["year"] is not None:
        year = vehicle["year"]
        if type(year) is not int or not 1886 <= year <= 2100:
            raise ValueError("سنة الموديل في vehicle غير صالحة.")
    for key in ("make", "model", "market", "equipment"):
        if key in vehicle:
            _optional_str(vehicle[key], f"vehicle.{key}")

    raw_modules = payload.get("modules")
    if not isinstance(raw_modules, list) or not raw_modules:
        raise ValueError("الحقل modules يجب أن يكون قائمة غير فارغة.")

    seen_ids: set[str] = set()
    seen_addresses: set[str] = set()
    modules: list[dict] = []
    for idx, mod in enumerate(raw_modules):
        if not isinstance(mod, dict):
            raise ValueError(f"عنصر الوحدة رقم {idx} ليس كائنًا.")
        _reject_write_payload(mod, f"modules[{idx}]")
        mod_id = _require_str(mod.get("module_id"), f"modules[{idx}].module_id")
        norm_id = mod_id.casefold()
        if norm_id in seen_ids:
            raise ValueError(f"تعارض: معرف الوحدة {mod_id} مكرر في الجرد.")
        seen_ids.add(norm_id)

        name = _require_str(mod.get("name"), f"modules[{idx}].name")
        address = _optional_str(mod.get("address"), f"modules[{idx}].address")
        if address is not None:
            norm_addr = address.casefold()
            if norm_addr in seen_addresses:
                raise ValueError(f"تعارض: عنوان الوحدة {address} مكرر بين وحدتين.")
            seen_addresses.add(norm_addr)

        status = mod.get("status", "ok")
        if status not in MODULE_STATUSES:
            raise ValueError(f"حالة الوحدة غير صالحة في modules[{idx}]: {status}")

        caps_raw = mod.get("capabilities", [])
        if not isinstance(caps_raw, list):
            raise ValueError(f"الحقل capabilities في {mod_id} يجب أن يكون قائمة.")
        seen_caps: set[str] = set()
        caps: list[dict] = []
        for c_idx, cap in enumerate(caps_raw):
            if not isinstance(cap, dict):
                raise ValueError(f"عنصر القدرة {c_idx} في {mod_id} ليس كائنًا.")
            _reject_write_payload(cap, f"{mod_id}.capabilities[{c_idx}]")
            cap_id = _require_str(cap.get("id"), f"{mod_id}.capabilities[{c_idx}].id")
            if cap_id.casefold() in seen_caps:
                raise ValueError(f"تعارض: معرف القدرة {cap_id} مكرر داخل الوحدة {mod_id}.")
            seen_caps.add(cap_id.casefold())
            kind = _require_str(cap.get("kind", "read"), f"{mod_id}.capabilities[{c_idx}].kind")
            if kind in FORBIDDEN_CAPABILITY_KINDS or kind not in ALLOWED_CAPABILITY_KINDS:
                raise ValueError(f"نوع قدرة غير مسموح في الجرد للقراءة فقط: {kind}")
            caps.append({
                "id": cap_id,
                "kind": kind,
                "label": _optional_str(cap.get("label"), f"{mod_id}.capabilities[{c_idx}].label") or cap_id,
            })

        modules.append({
            "module_id": mod_id,
            "name": name,
            "address": address,
            "bus": _optional_str(mod.get("bus"), f"modules[{idx}].bus"),
            "hardware_version": _optional_str(mod.get("hardware_version"), f"modules[{idx}].hardware_version"),
            "software_version": _optional_str(mod.get("software_version"), f"modules[{idx}].software_version"),
            "part_number": _optional_str(mod.get("part_number"), f"modules[{idx}].part_number"),
            "status": status,
            "capabilities": caps,
        })

    return {
        "schema_version": _optional_str(payload.get("schema_version"), "schema_version") or "module-inventory-v1",
        "read_only": True,
        "vehicle": dict(vehicle),
        "module_count": len(modules),
        "modules": modules,
    }


def load_inventory(path: str | Path) -> dict:
    """Read and validate one offline multi-module inventory JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return parse_inventory(data)


def load_inventories(paths: list[str | Path]) -> dict:
    """Load multiple offline inventory files and reject duplicate module IDs or addresses across them."""
    if not paths:
        raise ValueError("يلزم مسار ملف جرد واحد على الأقل.")
    combined_modules: list[dict] = []
    seen_ids: set[str] = set()
    seen_addresses: set[str] = set()
    sources: list[str] = []

    for p in paths:
        parsed = load_inventory(p)
        sources.append(str(p))
        for mod in parsed["modules"]:
            if mod["module_id"].casefold() in seen_ids:
                raise ValueError(f"تعارض عبر الملفات: معرف الوحدة {mod['module_id']} مكرر.")
            seen_ids.add(mod["module_id"].casefold())
            if mod["address"] is not None:
                if mod["address"].casefold() in seen_addresses:
                    raise ValueError(f"تعارض عبر الملفات: عنوان الوحدة {mod['address']} مكرر.")
                seen_addresses.add(mod["address"].casefold())
            combined_modules.append(mod)

    return {
        "read_only": True,
        "source_files": sources,
        "module_count": len(combined_modules),
        "modules": combined_modules,
    }
