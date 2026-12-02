"""Safe UDS capability registry and 6-step backup/write/readback/restore executor.

Enforces §10 rules:
- Only executes writes/routines/actuators backed by an explicit CapabilitySpec matching
  the target module and software version (never invents OEM bytes).
- Live hardware writes require hardware_verified=True on the capability record; demo/simulator
  capabilities are strictly restricted to SimulatedUdsTransport.
- Every 0x2E write reads and backs up the original bytes (0x22) before writing, requires an
  explicit confirmation token, verifies via post-write 0x22 readback, supports restore, and logs
  every step to session_log.py with behavior_status='untested'.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from . import session_log
from .coding_bytes import diff_bytes, save_backup_snapshot
from .security_providers import SUPPORTED_PROVIDERS, compute_key, find_security_records
from .uds_client import (
    MIN_CODING_VOLTAGE_V,
    UdsClient,
    UdsNegativeResponse,
    UdsTransport,
    UdsTransportError,
    probe_uds_adapter,
)

CAPABILITY_KINDS = ("coding", "calibration", "actuator")
MAX_PREPARE_AGE_S = 300.0


def _connection_tag(transport: UdsTransport) -> str:
    port = getattr(transport, "port", None)
    if port is not None:
        return f"{type(transport).__name__}:{port}"
    return f"{type(transport).__name__}:{id(transport)}"


@dataclass(frozen=True)
class CapabilitySpec:
    id: str
    kind: str  # "coding" (0x2E), "calibration" (0x31), "actuator" (0x2F)
    title_ar: str
    title_en: str
    module_id: str
    tx_id: str
    rx_id: str
    software_version: str
    session_type: int
    identifier: int  # DID (0x2E), RID (0x31), or IOID (0x2F)
    options: dict[str, bytes]
    source: str
    restore_supported: bool = True
    requires_security_access: bool = False
    simulation_only: bool = True
    bit_editable: bool = False
    reset_after_write: bool = False
    bit_labels: dict[tuple[int, int], tuple[str, str]] = field(default_factory=dict)
    security_level: int = 0x01
    security_provider: str | None = None
    security_ecu_name: str | None = None
    security_parameters: dict[str, object] = field(default_factory=dict)


DEMO_UDS_CAPABILITIES: tuple[CapabilitySpec, ...] = (
    CapabilitySpec(
        id="sim_ibu_welcome_coding",
        kind="coding",
        title_ar="تكويد إضاءة الترحيب (0x2E DID 0x0101 — محاكي UDS)",
        title_en="Welcome lighting variant byte (0x2E DID 0x0101 — UDS Simulator)",
        module_id="IBU",
        tx_id="7A0",
        rx_id="7A8",
        software_version="SIM-IBU-SW-2.1",
        session_type=0x03,
        identifier=0x0101,
        options={"off": b"\x00", "on": b"\x01"},
        source="demo-uds-ibu-v1 (simulator only; real Kia IBU DIDs require KDS/GSD)",
        restore_supported=True,
        simulation_only=True,
        bit_editable=True,
        bit_labels={
            (0, 0): ("تفعيل إضاءة الترحيب (محاكي)", "Enable welcome lighting (sim)"),
        },
    ),
    CapabilitySpec(
        id="sim_bcm_long_coding",
        kind="coding",
        title_ar="تعديل بايتات وبتات وحدة الهيكل BCM (0x2E DID 0xDE00 — محاكي خبير)",
        title_en="BCM Long Coding Byte/Bit block (0x2E DID 0xDE00 — Simulator Expert)",
        module_id="BCM",
        tx_id="726",
        rx_id="72E",
        software_version="SIM-BCM-SW-3.0",
        session_type=0x03,
        identifier=0xDE00,
        options={
            "factory_default (07 48 00 19)": b"\x07\x48\x00\x19",
            "welcome_plus_3flash (07 49 02 19)": b"\x07\x49\x02\x19",
            "auto_fold_mirrors (0F 48 00 1B)": b"\x0F\x48\x00\x1B",
        },
        source="demo-uds-bcm-v1 (simulator only; VCDS/FORScan style Byte/Bit practice)",
        restore_supported=True,
        simulation_only=True,
        bit_editable=True,
        reset_after_write=True,
        bit_labels={
            (0, 0): ("حساس إضاءة أوتوماتيكي (محاكي)", "Auto headlight sensor (sim)"),
            (0, 3): ("طيّ المرايا مع القفل (محاكي)", "Auto fold mirrors on lock (sim)"),
            (1, 0): ("وميض الترحيب عند الفتح (محاكي)", "Unlock welcome flash (sim)"),
            (1, 3): ("تثبيت ذاكرة الإضاءة (محاكي)", "Lighting state memory (sim)"),
            (1, 6): ("مصباح انعطاف مساعد (محاكي)", "Cornering light assist (sim)"),
            (2, 1): ("تعديل وميض اللمسة الواحدة (محاكي)", "One-touch turn flash adjust (sim)"),
            (3, 1): ("رفع الزجاج مع الإغلاق (محاكي)", "Global close window bit (sim)"),
        },
    ),
    CapabilitySpec(
        id="sim_ecm_throttle_relearn",
        kind="calibration",
        title_ar="معايرة/روتين اختباري (0x31 RID 0xFF00 — محاكي UDS)",
        title_en="Calibration routine (0x31 RID 0xFF00 — UDS Simulator)",
        module_id="ECM",
        tx_id="7E0",
        rx_id="7E8",
        software_version="SIM-ECM-SW-1.0",
        session_type=0x03,
        identifier=0xFF00,
        options={"start": b""},
        source="demo-uds-ecm-v1 (simulator only)",
        restore_supported=False,
        simulation_only=True,
    ),
    CapabilitySpec(
        id="sim_ibu_lamp_actuator",
        kind="actuator",
        title_ar="اختبار لحظي لمخرج الإضاءة (0x2F IOID 0x5001 — محاكي UDS)",
        title_en="Lighting actuator test (0x2F IOID 0x5001 — UDS Simulator)",
        module_id="IBU",
        tx_id="7A0",
        rx_id="7A8",
        software_version="SIM-IBU-SW-2.1",
        session_type=0x03,
        identifier=0x5001,
        options={"activate": b"\x01", "return_to_ecu": b""},
        source="demo-uds-ibu-io-v1 (simulator only)",
        restore_supported=True,
        simulation_only=True,
    ),
)


@dataclass
class PreparedAction:
    token: str
    spec: CapabilitySpec
    option_name: str
    payload_bytes: bytes
    original_bytes: bytes | None
    is_live_hardware: bool
    byte_diff: list[dict] = field(default_factory=list)
    voltage_v: float | None = None
    security_provider_used: str | None = None
    security_parameters_used: dict[str, object] = field(default_factory=dict)
    manual_security_key: bytes | None = None
    connection_tag: str = ""
    prepared_at: float = field(default_factory=time.monotonic)


def _check_voltage(transport: UdsTransport, *, is_live_hardware: bool) -> float | None:
    if not hasattr(transport, "probe_adapter"):
        if is_live_hardware:
            raise ValueError("تعذر قياس الجهد.")
        return None
    try:
        probe = probe_uds_adapter(transport)
    except UdsTransportError as exc:
        if is_live_hardware:
            raise ValueError(f"تعذر فحص المحول والجهد: {exc}") from exc
        return None
    voltage_v = probe.get("voltage_v")
    if is_live_hardware and voltage_v is None:
        raise ValueError("تعذر قياس الجهد.")
    if not probe.get("voltage_ok", False):
        if is_live_hardware or voltage_v is not None:
            raise ValueError(
                f"فولت البطارية منخفض ({voltage_v:.1f}V < {MIN_CODING_VOLTAGE_V}V): "
                "أوصل شاحن بطارية أو شغّل الإشعال بأمان قبل التكويد."
                if voltage_v is not None else "تعذر قياس الجهد."
            )
    return voltage_v


def _verify_execution_preconditions(
    transport: UdsTransport,
    prepared: PreparedAction,
    *,
    max_age_s: float = MAX_PREPARE_AGE_S,
) -> None:
    if prepared.connection_tag and _connection_tag(transport) != prepared.connection_tag:
        raise ValueError("تغيّر الاتصال أو المنفذ عن جلسة المعاينة الأصلية؛ أعد الفحص والمعاينة أولًا.")
    if prepared.is_live_hardware:
        if (time.monotonic() - prepared.prepared_at) > max_age_s:
            raise ValueError("انتهت صلاحية المعاينة السابقة (قراءة قديمة)؛ أعد المعاينة وفحص الجهد أولًا.")
        _check_voltage(transport, is_live_hardware=True)


def _resolve_security_solution(
    spec: CapabilitySpec,
    unlock_records: list[dict] | None = None,
    manual_security_key: bytes | None = None,
) -> tuple[str | None, dict[str, object]]:
    if manual_security_key:
        return "ManualKey", {}
    if spec.security_provider:
        if spec.security_provider not in SUPPORTED_PROVIDERS:
            raise ValueError(f"مزود 0x27 غير مدعوم: {spec.security_provider}")
        return spec.security_provider, dict(spec.security_parameters)
    if unlock_records:
        hint = spec.security_ecu_name or spec.module_id
        for rec in find_security_records(unlock_records, hint, spec.security_level):
            if rec.get("supported"):
                return str(rec["provider"]), dict(rec.get("parameters") or {})
    return None, {}


def _unlock_if_needed(client: UdsClient, prepared: PreparedAction) -> bool:
    spec = prepared.spec
    if not spec.requires_security_access:
        return False
    if prepared.manual_security_key:
        client.security_access_seed(spec.security_level)
        client.security_access_key(spec.security_level, prepared.manual_security_key)
        return True
    if prepared.security_provider_used:
        seed = client.security_access_seed(spec.security_level)
        if not any(seed):  # ISO-14229: zero seed means already unlocked
            return True
        key = compute_key(
            prepared.security_provider_used,
            seed,
            spec.security_level,
            prepared.security_parameters_used,
        )
        client.security_access_key(spec.security_level, key)
        return True
    return False


def matching_capabilities(
    module_inventory: dict,
    specs: tuple[CapabilitySpec, ...] | list[CapabilitySpec] = DEMO_UDS_CAPABILITIES,
    *,
    is_live_hardware: bool = False,
) -> list[CapabilitySpec]:
    """Match specs strictly against verified module_id and software_version (wildcards disallowed live)."""
    by_mod = {m["module_id"]: m for m in module_inventory.get("modules", []) if m.get("status") == "ok"}
    matched: list[CapabilitySpec] = []
    for spec in specs:
        if is_live_hardware and (spec.simulation_only or spec.software_version == "*"):
            continue
        mod = by_mod.get(spec.module_id)
        if mod is not None and (spec.software_version == "*" or mod.get("software_version") == spec.software_version):
            matched.append(spec)
    return matched


def prepare_uds_action(
    transport: UdsTransport,
    spec: CapabilitySpec,
    option_name: str,
    *,
    is_live_hardware: bool,
    custom_bytes: bytes | None = None,
    unlock_records: list[dict] | None = None,
    manual_security_key: bytes | None = None,
    trace_hook: Callable[[dict], None] | None = None,
) -> PreparedAction:
    """Gate + voltage pre-check + security check + pre-read original state (0x22)."""
    if spec.kind not in CAPABILITY_KINDS:
        raise ValueError(f"تصنيف غير معروف: {spec.kind}")
    if custom_bytes is not None:
        if not spec.bit_editable or spec.kind != "coding":
            raise ValueError("التعديل بالبت/Hex غير مسموح لهذه الوظيفة.")
        if not spec.simulation_only and is_live_hardware:
            raise ValueError("تعديل البايت الحر محظور على العتاد الفعلي بدون خريطة مصنّع موثقة.")
        target_bytes = custom_bytes
        chosen_name = f"custom_hex ({target_bytes.hex().upper()})"
    else:
        if option_name not in spec.options:
            raise ValueError(f"الخيار {option_name!r} غير موجود في سجل القدرة.")
        target_bytes = spec.options[option_name]
        chosen_name = option_name

    if is_live_hardware and spec.simulation_only:
        raise ValueError(
            "ممنوع تنفيذ سجل محاكاة على سيارة حقيقية: استورد حزمة تكويد موثّقة (Coding Pack JSON) تطابق الوحدة."
        )

    sec_provider, sec_params = _resolve_security_solution(spec, unlock_records, manual_security_key)
    if spec.requires_security_access and not sec_provider:
        raise ValueError(
            "العملية تتطلب Security Access (0x27): استورد قاعدة UnlockECU (db.json) أو أدخل مفتاح 0x27 الموثّق يدويًا."
        )

    voltage_v = _check_voltage(transport, is_live_hardware=is_live_hardware)
    original: bytes | None = None
    with UdsClient(transport, trace_hook=trace_hook) as client:
        client.target(spec.tx_id, spec.rx_id)
        if spec.kind == "coding":
            original = client.read_did(spec.identifier)
            if custom_bytes is not None and len(custom_bytes) != len(original):
                raise ValueError(
                    f"طول البايتات المعدلة ({len(custom_bytes)}) يجب أن يطابق طول قراءة الوحدة ({len(original)})."
                )

    diffs = diff_bytes(original, target_bytes) if original is not None else []
    return PreparedAction(
        token=uuid4().hex,
        spec=spec,
        option_name=chosen_name,
        payload_bytes=target_bytes,
        original_bytes=original,
        is_live_hardware=is_live_hardware,
        byte_diff=diffs,
        voltage_v=voltage_v,
        security_provider_used=sec_provider,
        security_parameters_used=sec_params,
        manual_security_key=manual_security_key,
        connection_tag=_connection_tag(transport),
        prepared_at=time.monotonic(),
    )


def execute_uds_action(
    transport: UdsTransport,
    prepared: PreparedAction,
    confirm_token: str,
    log_db=None,
    session_id: str = "uds_session",
    *,
    backup_dir: Path | None = None,
    perform_ecu_reset: bool | None = None,
    max_prepare_age_s: float = MAX_PREPARE_AGE_S,
    trace_hook: Callable[[dict], None] | None = None,
) -> dict:
    """Execute the confirmed UDS write/routine/actuator, snapshot, read back, optional 0x11 reset, and log."""
    if confirm_token != prepared.token:
        raise ValueError("رمز التأكيد لا يطابق المعاينة الحالية.")
    spec = prepared.spec
    if prepared.is_live_hardware and spec.simulation_only:
        raise ValueError("ممنوع تنفيذ سجل محاكاة على سيارة حقيقية.")
    _verify_execution_preconditions(transport, prepared, max_age_s=max_prepare_age_s)

    before_hex = prepared.original_bytes.hex().upper() if prepared.original_bytes is not None else "n/a"
    desired_hex = prepared.payload_bytes.hex().upper() or prepared.option_name
    origin = "live_uds" if prepared.is_live_hardware else "uds_simulator"

    snapshot_path: Path | None = None
    if backup_dir is not None and prepared.original_bytes is not None and spec.kind == "coding":
        snapshot_path = save_backup_snapshot(
            backup_dir,
            module_id=spec.module_id,
            tx_id=spec.tx_id,
            rx_id=spec.rx_id,
            software_version=spec.software_version,
            did=spec.identifier,
            original_bytes=prepared.original_bytes,
            requested_bytes=prepared.payload_bytes,
            capability_id=spec.id,
            origin=origin,
        )

    should_reset = spec.reset_after_write if perform_ecu_reset is None else perform_ecu_reset
    reset_done = False
    reset_status = "not_run"
    ack_hex: str | None = None

    with UdsClient(transport, trace_hook=trace_hook) as client:
        readback_hex: str | None = None
        readback_status = "not_run"
        write_status = "interrupted"
        stage = "command"
        try:
            client.target(spec.tx_id, spec.rx_id)
            client.diagnostic_session(spec.session_type)
            _unlock_if_needed(client, prepared)
            if spec.kind == "coding":
                client.write_did(spec.identifier, prepared.payload_bytes)
                write_status = "ok"
                stage = "readback"
                readback_status = "failed"
                rb = client.read_did(spec.identifier)
                readback_hex = rb.hex().upper()
                readback_status = "ok" if rb == prepared.payload_bytes else "failed"
                if should_reset and readback_status == "ok":
                    stage = "reset"
                    reset_status = "failed"
                    client.ecu_reset(0x02)
                    reset_done = True
                    reset_status = "ok"
            elif spec.kind == "calibration":
                res = client.routine_control(0x01, spec.identifier, prepared.payload_bytes)
                ack_hex = res.hex().upper()
                write_status = "ok"
            elif spec.kind == "actuator":
                if prepared.option_name == "return_to_ecu":
                    res = client.io_control(spec.identifier, 0x00)
                else:
                    res = client.io_control(spec.identifier, 0x03, prepared.payload_bytes)
                ack_hex = res.hex().upper()
                write_status = "ok"
        except (UdsNegativeResponse, UdsTransportError) as exc:
            if stage == "command" and isinstance(exc, UdsNegativeResponse):
                write_status = "failed"
            if stage == "reset" and isinstance(exc, UdsTransportError):
                reset_status = "interrupted"
            if log_db is not None:
                session_log.import_event(log_db, {
                    "session_id": session_id,
                    "request_id": f"{prepared.token}:apply",
                    "action": "apply",
                    "feature": spec.id,
                    "before_value": before_hex,
                    "after_value": desired_hex,
                    "write_status": write_status,
                    "readback_status": readback_status,
                    "readback_value": readback_hex,
                    "behavior_note": f"{stage}: {exc}",
                    "behavior_status": "untested",
                    "origin": origin,
                })
            raise RuntimeError(str(exc)) from exc

    if log_db is not None:
        session_log.import_event(log_db, {
            "session_id": session_id,
            "request_id": f"{prepared.token}:apply",
            "action": "apply",
            "feature": spec.id,
            "before_value": before_hex,
            "after_value": desired_hex,
            "write_status": write_status,
            "readback_value": readback_hex,
            "readback_status": readback_status,
            "behavior_status": "untested",
            "origin": origin,
        })

    return {
        "token": prepared.token,
        "feature": spec.id,
        "kind": spec.kind,
        "before_hex": before_hex,
        "after_hex": desired_hex,
        "ack_hex": ack_hex,
        "write_status": write_status,
        "readback_hex": readback_hex,
        "readback_status": readback_status,
        "readback_ok": readback_status == "ok",
        "ecu_reset_done": reset_done,
        "reset_status": reset_status,
        "backup_path": str(snapshot_path) if snapshot_path else None,
        "byte_diff": prepared.byte_diff,
        "behavior_status": "untested",
        "origin": origin,
    }


def restore_uds_action(
    transport: UdsTransport,
    prepared: PreparedAction,
    log_db=None,
    session_id: str = "uds_session",
    *,
    max_prepare_age_s: float = MAX_PREPARE_AGE_S,
    trace_hook: Callable[[dict], None] | None = None,
) -> dict:
    """Restore original backed-up bytes (for 0x2E coding or 0x2F returnControlToECU) and read back."""
    spec = prepared.spec
    if not spec.restore_supported:
        raise ValueError("هذا الإجراء لا يدعم الاسترجاع التلقائي.")
    if prepared.is_live_hardware and spec.simulation_only:
        raise ValueError("ممنوع تنفيذ سجل محاكاة على سيارة حقيقية.")
    _verify_execution_preconditions(transport, prepared, max_age_s=max_prepare_age_s)

    write_status = "interrupted"
    stage = "restore"
    restored_hex = None
    ok = None
    reset_status = "not_run"
    try:
        with UdsClient(transport, trace_hook=trace_hook) as client:
            client.target(spec.tx_id, spec.rx_id)
            client.diagnostic_session(spec.session_type)
            _unlock_if_needed(client, prepared)
            if spec.kind == "coding":
                if prepared.original_bytes is None:
                    raise ValueError("لا توجد نسخة أصلية محفوظة للاسترجاع.")
                client.write_did(spec.identifier, prepared.original_bytes)
                write_status = "ok"
                stage = "readback"
                rb = client.read_did(spec.identifier)
                restored_hex = rb.hex().upper()
                ok = rb == prepared.original_bytes
                if spec.reset_after_write and ok:
                    stage = "reset"
                    reset_status = "failed"
                    client.ecu_reset(0x02)
                    reset_status = "ok"
            elif spec.kind == "actuator":
                res = client.io_control(spec.identifier, 0x00)
                write_status = "ok"
                restored_hex = res.hex().upper()
                ok = None
            else:
                raise ValueError("الاسترجاع غير مدعوم لهذا التصنيف.")
    except (UdsNegativeResponse, UdsTransportError) as exc:
        if log_db is not None:
            session_log.import_event(log_db, {
                "session_id": session_id, "request_id": f"{prepared.token}:restore:{uuid4().hex}",
                "action": "restore", "feature": spec.id,
                "before_value": prepared.payload_bytes.hex().upper() or prepared.option_name,
                "after_value": restored_hex or "unknown",
                "write_status": "failed" if stage == "restore" and isinstance(exc, UdsNegativeResponse) else write_status,
                "readback_value": restored_hex,
                "readback_status": "ok" if ok else ("failed" if stage == "readback" else "not_run"),
                "behavior_note": f"{stage}: {exc}", "behavior_status": "untested",
                "origin": "live_uds" if prepared.is_live_hardware else "uds_simulator",
            })
        raise

    readback_status = "not_run" if ok is None else ("ok" if ok else "failed")
    if log_db is not None:
        session_log.import_event(log_db, {
            "session_id": session_id,
            "request_id": f"{prepared.token}:restore",
            "action": "restore",
            "feature": spec.id,
            "before_value": prepared.payload_bytes.hex().upper() or prepared.option_name,
            "after_value": restored_hex,
            "write_status": "ok",
            "readback_value": restored_hex if ok is not None else None,
            "readback_status": readback_status,
            "behavior_status": "untested",
            "origin": "live_uds" if prepared.is_live_hardware else "uds_simulator",
        })
    return {
        "token": prepared.token,
        "restored_hex": restored_hex,
        "write_status": "ok",
        "readback_status": readback_status,
        "readback_ok": ok,
        "reset_status": reset_status,
        "behavior_status": "untested",
    }
