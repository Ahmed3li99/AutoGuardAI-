"""Safe UDS capability registry and 6-step backup/write/readback/restore executor.

Enforces §10 rules:
- Only executes writes/routines/actuators backed by an explicit CapabilitySpec matching
  the target module and software version (never invents OEM bytes).
- A real car takes only permanent coding (0x2E) from a capability whose record is not
  simulation-only, on a module whose software version (F195) equals the capability's.
  Demo/simulator capabilities stay on SimulatedUdsTransport.
- Every 0x2E write reads and backs up the original bytes (0x22) before writing, requires an
  explicit confirmation token, verifies via post-write 0x22 readback, supports restore, and logs
  every step to session_log.py with behavior_status='untested'.
- Right before anything that changes the module, execute and restore re-read the module's
  identity and the value being changed, and refuse on any difference from the preview (REV-039).
  A prepared action runs once; a real adapter sends changes only inside a LiveWritePermit.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from . import session_log
from .coding_bytes import diff_bytes, hex_to_bytes, save_backup_snapshot
try:    # the ported 0x27 unlock algorithms stay in the source tree but not in the EXE (plan of 6 Dec 2026, phase 1)
    from .security_providers import SUPPORTED_PROVIDERS, compute_key, find_security_records
except ImportError:     # no provider is supported: a pack that names one is refused; a hand-typed key still works
    SUPPORTED_PROVIDERS: tuple[str, ...] = ()

    def compute_key(*_args, **_kwargs) -> bytes:
        raise ValueError("فك الحماية 0x27 مش موجود في النسخة دي.")

    def find_security_records(*_args, **_kwargs) -> list[dict]:
        return []
from .uds_client import (
    MIN_CODING_VOLTAGE_V,
    LiveWritePermit,
    UdsClient,
    UdsNegativeResponse,
    UdsTransport,
    UdsTransportError,
    decode_ascii_did,
    probe_uds_adapter,
)

CAPABILITY_KINDS = ("coding", "calibration", "actuator")
MAX_PREPARE_AGE_S = 300.0
# Identity DIDs re-read before every change: VIN, part number, serial, hardware and software version.
IDENTITY_DIDS: tuple[int, ...] = (0xF190, 0xF187, 0xF18C, 0xF191, 0xF195)
# On a real car only permanent coding, which has a backup and a restore, is allowed for now.
LIVE_KINDS = ("coding",)
PERMIT_TTL_S = 60.0
SETTLE_READS = 3
SETTLE_WAIT_S = 1.0

REPEAT_REFUSAL = "الأمر ده اتبعت قبل كده. اعمل معاينة جديدة الأول، علشان مفيش أمر يتكرر من غير قراءة وتحقق."
IDENTITY_REFUSAL = (
    "الوحدة اللي على الاتصال دلوقتي مش هي اللي اتعملها المعاينة (الهوية اختلفت). "
    "مفيش أي أمر اتبعت. افحص الوحدات واعمل معاينة جديدة."
)
VALUE_REFUSAL = "القيمة اللي في الوحدة اتغيرت من وقت المعاينة. مفيش أي أمر اتبعت. اعمل معاينة جديدة."


class TargetMismatchError(ValueError):
    """The module on the line is not the previewed one, or its value moved since the preview."""


class WriteOutcomeError(RuntimeError):
    """A step failed after the module may have changed; ``result`` holds what a read-back found."""

    def __init__(self, message: str, result: dict):
        super().__init__(message)
        self.result = result

    @property
    def module_changed(self) -> bool | None:
        """True when the module holds a new value, False when it kept the original, None when unknown."""
        return self.result.get("module_changed")


def identity_fingerprint(identity: dict[int, bytes]) -> str:
    """Short digest of a module's identity reads, safe to log (no raw VIN or serial)."""
    if not identity:
        return ""
    text = "\n".join(f"{did:04X}={value.hex()}" for did, value in sorted(identity.items()))
    return hashlib.sha256(text.encode("ascii")).hexdigest()[:16]


def _can_id(can_id: str) -> str:
    return can_id.strip().upper().removeprefix("0X")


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
    # SHA-256 of the installed pack file this capability came from ("" for built-in demos).
    pack_sha256: str = ""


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
    # Identity DIDs the module answered at preview time; re-read and compared before any change.
    identity: dict[int, bytes] = field(default_factory=dict)
    # Set once a change has been attempted, so the same preview can never send it again.
    attempted: bool = False
    # When the module's identity and value were last read and matched.
    verified_at: float = field(default_factory=time.monotonic)


# Identity that tells one unit from another of the same part and software: the VIN or the unit's serial number.
DISTINGUISHING_DIDS = (0xF190, 0xF18C)
# When the module names neither, the car's VIN read from the engine module stands in, under this key (REV-039).
CAR_VIN_KEY = -0xF190
ENGINE_TX, ENGINE_RX = "7E0", "7E8"


def _meaningful(value: bytes | None) -> bool:
    """An identity value that can tell units apart: not empty, and not padding (all zero bytes, 0xFF, spaces or
    one repeated character such as seventeen '0'), Codex 4 Dec 2026 (REV-039)."""
    if not value:
        return False
    core = value.strip(b"\x00\xff \t")
    return len(set(core)) > 1


# ISO 3779: seventeen characters, digits and capital letters except I, O and Q. Zeros and repeated characters
# inside a real VIN are normal, and the check digit is only required in some markets, so neither is checked.
VIN_CHARS = frozenset(b"0123456789ABCDEFGHJKLMNPRSTUVWXYZ")
MIN_SERIAL_LEN = 4


def _valid_vin(value: bytes | None) -> bool:
    """A VIN that can identify a car: seventeen ISO 3779 characters after trailing padding (REV-039, MSG-037:
    a two-character VIN with a matching software version was accepted)."""
    if not _meaningful(value):
        return False
    core = value.strip(b"\x00\xff \t")
    return len(core) == 17 and all(c in VIN_CHARS for c in core)


def _identifies(key: int, value: bytes | None) -> bool:
    """Whether this identity value can tell this unit from another: a valid VIN from the module or the engine,
    or a serial number of at least four characters that is not padding."""
    if key in (0xF190, CAR_VIN_KEY):
        return _valid_vin(value)
    return _meaningful(value) and len(value.strip(b"\x00\xff \t")) >= MIN_SERIAL_LEN


def _distinguished(identity: dict[int, bytes]) -> bool:
    return any(_identifies(key, identity.get(key)) for key in (*DISTINGUISHING_DIDS, CAR_VIN_KEY))


def _read_identity(client: UdsClient, spec: CapabilitySpec | None = None, *, car_vin: bool = False) -> dict[int, bytes]:
    """The module's identity DIDs; with ``car_vin`` and no usable VIN or serial from the module, also the car's
    VIN from the engine module (the module is addressed again afterwards)."""
    identity = client.read_dids_bulk(list(IDENTITY_DIDS))
    if car_vin and spec is not None and not any(_identifies(d, identity.get(d)) for d in DISTINGUISHING_DIDS):
        client.target(ENGINE_TX, ENGINE_RX)
        try:
            identity[CAR_VIN_KEY] = client.read_did(0xF190)
        except (UdsNegativeResponse, UdsTransportError):
            pass
        finally:
            client.target(spec.tx_id, spec.rx_id)
    return identity


def _check_live_identity(spec: CapabilitySpec, identity: dict[int, bytes]) -> None:
    """A real module must be told apart from any other unit, and its software version must be the capability's."""
    if not _distinguished(identity):
        raise TargetMismatchError(
            "الوحدة دي ما بتديش رقم يميزها (رقم الشاسيه أو الرقم المسلسل)، ورقم الشاسيه ما اتقراش من وحدة "
            "الموتور كمان، فمش هقدر أتأكد وقت الكتابة إنها نفس الوحدة. مفيش أمر اتبعت."
        )
    software = identity.get(0xF195)
    if software is None:
        raise TargetMismatchError(
            "الوحدة ما ردتش بإصدار برنامجها (F195)، فمش هقدر أتأكد إن الإجراء معمول لها. مفيش أمر اتبعت."
        )
    found = decode_ascii_did(software)
    if found != spec.software_version:
        raise TargetMismatchError(
            f"إصدار برنامج الوحدة ({found}) مش هو اللي الإجراء معمول له ({spec.software_version}). مفيش أمر اتبعت."
        )


def _verify_target(client: UdsClient, prepared: PreparedAction, *, accept: tuple[bytes | None, ...] | None) -> bytes | None:
    """Re-read identity and the coding value; refuse unless both still match the preview (REV-039).

    Only reads (0x22) are sent here, so a refusal leaves the module untouched.
    """
    fresh = _read_identity(client, prepared.spec, car_vin=CAR_VIN_KEY in prepared.identity)
    if fresh != prepared.identity or (prepared.is_live_hardware and not _distinguished(fresh)):
        raise TargetMismatchError(IDENTITY_REFUSAL)
    current = None
    if prepared.spec.kind == "coding":
        current = client.read_did(prepared.spec.identifier)
        if accept is not None and current not in accept:
            raise TargetMismatchError(VALUE_REFUSAL)
    prepared.verified_at = time.monotonic()
    return current


def _settle_after_error(client: UdsClient, spec: CapabilitySpec, *, sleep: Callable[[float], None] = time.sleep) -> bytes | None:
    """Read the coding value back after a failed or unanswered write. Never resends the write."""
    for attempt in range(SETTLE_READS):
        try:
            return client.read_did(spec.identifier)
        except UdsNegativeResponse as exc:
            if exc.nrc not in (0x21, 0x78):  # only "busy" and "still working" are worth waiting for
                return None
        except UdsTransportError:
            pass
        if attempt + 1 < SETTLE_READS:
            sleep(SETTLE_WAIT_S)
    return None


@contextmanager
def _write_window(transport: UdsTransport, prepared: PreparedAction, *, payload: bytes, reset: bool) -> Iterator[None]:
    """Let a real adapter send exactly this action's frames, once, for a short time."""
    if not hasattr(transport, "write_permit"):
        yield
        return
    spec = prepared.spec
    frames = {bytes([0x10, spec.session_type])}
    if spec.kind == "coding":
        frames.add(bytes([0x2E, (spec.identifier >> 8) & 0xFF, spec.identifier & 0xFF]) + payload)
    if reset:
        frames.add(bytes([0x11, 0x02]))
    transport.write_permit = LiveWritePermit(
        port=str(getattr(transport, "port", "")),
        tx_id=_can_id(spec.tx_id),
        rx_id=_can_id(spec.rx_id),
        frames=frozenset(frames),
        security_level=spec.security_level if spec.requires_security_access else None,
        expires_at=time.monotonic() + PERMIT_TTL_S,
    )
    try:
        yield
    finally:
        transport.write_permit = None


def _save_verified_backup(backup_dir: Path, prepared: PreparedAction, origin: str) -> Path:
    """Write the pre-change backup and read it back; refuse the change if it does not round-trip."""
    spec = prepared.spec
    path = save_backup_snapshot(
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
        identity_fingerprint=identity_fingerprint(prepared.identity),
    )
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        same = hex_to_bytes(saved["original_hex"]) == prepared.original_bytes
    except (OSError, ValueError, KeyError) as exc:
        raise ValueError(f"النسخة الاحتياطية ما اتقريتش صح بعد حفظها ({exc}). مفيش أمر اتبعت.") from exc
    if not same:
        raise ValueError("النسخة الاحتياطية المحفوظة مش مطابقة للقيمة الأصلية. مفيش أمر اتبعت.")
    return path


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


def _verify_link(transport: UdsTransport, prepared: PreparedAction) -> None:
    """Same connection, and on a real car a measured, healthy battery; no age limit (restore)."""
    if prepared.connection_tag and _connection_tag(transport) != prepared.connection_tag:
        raise ValueError("تغيّر الاتصال أو المنفذ عن جلسة المعاينة الأصلية؛ أعد الفحص والمعاينة أولًا.")
    if prepared.is_live_hardware:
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
    if is_live_hardware and spec.kind not in LIVE_KINDS:
        raise ValueError(
            "على العربية الحقيقية متاح التكويد الدائم بس (0x2E)، لأن له نسخة احتياطية واسترجاع. "
            "الروتين والاختبار اللحظي لسه مش متاحين على العربية."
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
        identity = _read_identity(client, spec, car_vin=is_live_hardware)
        if is_live_hardware:
            _check_live_identity(spec, identity)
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
        identity=identity,
    )


def _settled_note(found: bytes | None, prepared: PreparedAction) -> str:
    if found is None:
        return "القراءة بعد الخطأ فشلت، فحالة الوحدة مش معروفة"
    if found == prepared.payload_bytes:
        return "القراءة بعد الخطأ: الوحدة خدت القيمة الجديدة"
    if found == prepared.original_bytes:
        return "القراءة بعد الخطأ: الوحدة لسه على القيمة الأصلية"
    return f"القراءة بعد الخطأ: قيمة غير متوقعة {found.hex().upper()}"


def _outcome_text(module_changed: bool | None) -> str:
    if module_changed is True:
        return "الوحدة اتغيرت فعلًا، وتقدر ترجّع الأصل من زرار الاسترجاع."
    if module_changed is False:
        return "الوحدة لسه على القيمة الأصلية."
    return "حالة الوحدة مش معروفة. اقرا القيمة أو استرجع الأصل قبل أي محاولة تانية."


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
    """Execute the confirmed UDS write/routine/actuator, snapshot, read back, optional 0x11 reset, and log.

    Before anything that changes the module it re-reads the module's identity and the value being
    changed, and refuses on any difference from the preview (REV-039). A prepared action runs once.
    On a real car a coding write needs a backup folder, and the backup is read back before the write.
    After a failed or unanswered write it reads the value back instead of assuming, and raises
    WriteOutcomeError carrying what it found.
    """
    if confirm_token != prepared.token:
        raise ValueError("رمز التأكيد لا يطابق المعاينة الحالية.")
    spec = prepared.spec
    if prepared.is_live_hardware and spec.simulation_only:
        raise ValueError("ممنوع تنفيذ سجل محاكاة على سيارة حقيقية.")
    if prepared.attempted:
        raise ValueError(REPEAT_REFUSAL)
    _verify_execution_preconditions(transport, prepared, max_age_s=max_prepare_age_s)
    if prepared.is_live_hardware and spec.kind == "coding" and backup_dir is None:
        raise ValueError("الكتابة على العربية لازم يكون ليها فولدر نسخ احتياطية، ومفيش فولدر اتحدد. مفيش أمر اتبعت.")

    before_hex = prepared.original_bytes.hex().upper() if prepared.original_bytes is not None else "n/a"
    desired_hex = prepared.payload_bytes.hex().upper() or prepared.option_name
    origin = "live_uds" if prepared.is_live_hardware else "uds_simulator"
    should_reset = spec.reset_after_write if perform_ecu_reset is None else perform_ecu_reset

    snapshot_path: Path | None = None
    reset_done = False
    reset_status = "not_run"
    ack_hex: str | None = None
    readback_hex: str | None = None
    readback_status = "not_run"
    write_status = "interrupted"
    stage = "command"
    module_changed: bool | None = None

    def outcome() -> dict:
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
            "module_changed": module_changed,
        }

    def log(note: str | None = None) -> None:
        if log_db is None:
            return
        event = {
            "session_id": session_id,
            "request_id": f"{prepared.token}:apply",
            "action": "apply",
            "feature": spec.id,
            "before_value": before_hex,
            "after_value": desired_hex,
            "write_status": write_status,
            "readback_status": readback_status,
            "readback_value": readback_hex,
            "behavior_status": "untested",
            "origin": origin,
        }
        if note:
            event["behavior_note"] = note
        session_log.import_event(log_db, event)

    with UdsClient(transport, trace_hook=trace_hook) as client:
        client.target(spec.tx_id, spec.rx_id)
        _verify_target(client, prepared, accept=(prepared.original_bytes,) if spec.kind == "coding" else None)
        if backup_dir is not None and prepared.original_bytes is not None and spec.kind == "coding":
            snapshot_path = _save_verified_backup(backup_dir, prepared, origin)
        prepared.attempted = True
        try:
            with _write_window(transport, prepared, payload=prepared.payload_bytes, reset=should_reset):
                client.diagnostic_session(spec.session_type)
                _unlock_if_needed(client, prepared)
                if spec.kind == "coding":
                    client.write_did(spec.identifier, prepared.payload_bytes)
                    write_status = "ok"
                    module_changed = True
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
            note = f"{stage}: {exc}"
            if stage == "command" and spec.kind == "coding":
                found = _settle_after_error(client, spec)
                note += " · " + _settled_note(found, prepared)
                readback_status = "failed"
                if found is not None:
                    readback_hex = found.hex().upper()
                    if found == prepared.payload_bytes:
                        write_status, readback_status = "ok", "ok"
                    module_changed = found != prepared.original_bytes
            log(note)
            raise WriteOutcomeError(f"{exc} · {_outcome_text(module_changed)}", outcome()) from exc

    log()
    return outcome()


def restore_uds_action(
    transport: UdsTransport,
    prepared: PreparedAction,
    log_db=None,
    session_id: str = "uds_session",
    *,
    max_prepare_age_s: float = MAX_PREPARE_AGE_S,
    trace_hook: Callable[[dict], None] | None = None,
) -> dict:
    """Restore original backed-up bytes (for 0x2E coding or 0x2F returnControlToECU) and read back.

    It first re-reads the module's identity and the coding value. The identity must match the
    preview, and the value must be either the one written or the original. The original means
    there is nothing to undo, so nothing is sent and write_status is "not_needed". On a real car
    the age limit applies to that fresh read, not to the preview, so a later restore still works.
    """
    spec = prepared.spec
    if not spec.restore_supported:
        raise ValueError("هذا الإجراء لا يدعم الاسترجاع التلقائي.")
    if prepared.is_live_hardware and spec.simulation_only:
        raise ValueError("ممنوع تنفيذ سجل محاكاة على سيارة حقيقية.")
    if spec.kind not in ("coding", "actuator"):
        raise ValueError("الاسترجاع غير مدعوم لهذا التصنيف.")
    if spec.kind == "coding" and prepared.original_bytes is None:
        raise ValueError("لا توجد نسخة أصلية محفوظة للاسترجاع.")
    _verify_link(transport, prepared)

    origin = "live_uds" if prepared.is_live_hardware else "uds_simulator"
    written_hex = prepared.payload_bytes.hex().upper() or prepared.option_name
    original = prepared.original_bytes or b""
    write_status = "interrupted"
    stage = "verify"
    restored_hex: str | None = None
    ok: bool | None = None
    reset_status = "not_run"
    try:
        with UdsClient(transport, trace_hook=trace_hook) as client:
            client.target(spec.tx_id, spec.rx_id)
            accept = (prepared.payload_bytes, prepared.original_bytes) if spec.kind == "coding" else None
            current = _verify_target(client, prepared, accept=accept)
            if prepared.is_live_hardware and (time.monotonic() - prepared.verified_at) > max_prepare_age_s:
                raise ValueError("القراءة اللي الاسترجاع مبني عليها بقت قديمة. جرّب تاني علشان تتقري من جديد.")
            if spec.kind == "coding" and current == original:
                return {
                    "token": prepared.token,
                    "restored_hex": current.hex().upper(),
                    "write_status": "not_needed",
                    "readback_status": "ok",
                    "readback_ok": True,
                    "reset_status": reset_status,
                    "behavior_status": "untested",
                }
            stage = "restore"
            with _write_window(transport, prepared, payload=original, reset=spec.reset_after_write):
                client.diagnostic_session(spec.session_type)
                _unlock_if_needed(client, prepared)
                if spec.kind == "coding":
                    client.write_did(spec.identifier, original)
                    write_status = "ok"
                    stage = "readback"
                    rb = client.read_did(spec.identifier)
                    restored_hex = rb.hex().upper()
                    ok = rb == original
                    if spec.reset_after_write and ok:
                        stage = "reset"
                        reset_status = "failed"
                        client.ecu_reset(0x02)
                        reset_status = "ok"
                else:
                    res = client.io_control(spec.identifier, 0x00)
                    write_status = "ok"
                    restored_hex = res.hex().upper()
                    ok = None
    except (UdsNegativeResponse, UdsTransportError) as exc:
        if log_db is not None and stage != "verify":
            session_log.import_event(log_db, {
                "session_id": session_id, "request_id": f"{prepared.token}:restore:{uuid4().hex}",
                "action": "restore", "feature": spec.id,
                "before_value": written_hex,
                "after_value": restored_hex or "unknown",
                "write_status": "failed" if stage == "restore" and isinstance(exc, UdsNegativeResponse) else write_status,
                "readback_value": restored_hex,
                "readback_status": "ok" if ok else ("failed" if stage == "readback" else "not_run"),
                "behavior_note": f"{stage}: {exc}", "behavior_status": "untested",
                "origin": origin,
            })
        raise

    readback_status = "not_run" if ok is None else ("ok" if ok else "failed")
    if log_db is not None:
        session_log.import_event(log_db, {
            "session_id": session_id,
            "request_id": f"{prepared.token}:restore",
            "action": "restore",
            "feature": spec.id,
            "before_value": written_hex,
            "after_value": restored_hex,
            "write_status": "ok",
            "readback_value": restored_hex if ok is not None else None,
            "readback_status": readback_status,
            "behavior_status": "untested",
            "origin": origin,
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
