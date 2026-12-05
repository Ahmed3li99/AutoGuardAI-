"""Real ISO-14229 (UDS) transport over ELM327 serial adapters and protocol-level simulator.

Provides:
- Elm327Transport: real pyserial ELM327 AT framing, CAN header targeting (ATSH/ATCRA),
  ISO-TP single-frame & multi-frame assembly, and bus error detection.
- SimulatedUdsEcu / SimulatedUdsTransport: real ISO-14229 frame responder for testing
  0x10 session control, 0x22 ReadDataByIdentifier, 0x2E WriteDataByIdentifier,
  0x31 RoutineControl, 0x2F IOControl, 0x3E TesterPresent, and 0x7F Negative Responses.
- UdsClient & scan_modules_uds: read-only multi-ECU identification scanner (0xF190/F187/F191/F195/F197)
  compatible with module_inventory.parse_inventory.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from .module_inventory import parse_inventory

_HEX_ID_RE = re.compile(r"^[0-9A-Fa-f]{3}$")
_PROMPT = b">"
MIN_CODING_VOLTAGE_V = 11.8

NRC_NAMES: dict[int, tuple[str, str]] = {
    0x10: ("رفض عام من الوحدة", "generalReject"),
    0x11: ("الخدمة غير مدعومة في هذه الوحدة", "serviceNotSupported"),
    0x12: ("الوظيفة الفرعية غير مدعومة", "subFunctionNotSupported"),
    0x13: ("طول الرسالة أو صيغتها غير صحيحة", "incorrectMessageLengthOrInvalidFormat"),
    0x22: ("شروط التشغيل غير متحققة", "conditionsNotCorrect"),
    0x24: ("ترتيب الطلبات غير صحيح", "requestSequenceError"),
    0x31: ("المعرف أو القيمة خارج النطاق", "requestOutOfRange"),
    0x33: ("الوصول مرفوض: يتطلب فك حماية (Security Access)", "securityAccessDenied"),
    0x35: ("مفتاح الحماية غير صحيح", "invalidKey"),
    0x36: ("تجاوز عدد محاولات الحماية المسموح به", "exceededNumberOfAttempts"),
    0x37: ("مهلة قفل الأمان لم تنتهِ بعد", "requiredTimeDelayNotExpired"),
    0x70: ("الرفع أو التنزيل مرفوض", "uploadDownloadNotAccepted"),
    0x72: ("فشل عام في البرمجة", "generalProgrammingFailure"),
    0x78: ("الوحدة تطلب مهلة إضافية (responsePending)", "requestCorrectlyReceived-ResponsePending"),
    0x7E: ("الوظيفة الفرعية غير مدعومة في الجلسة الحالية", "subFunctionNotSupportedInActiveSession"),
    0x7F: ("الخدمة غير مدعومة في الجلسة الحالية (يلزم جلسة موسعة)", "serviceNotSupportedInActiveSession"),
}

SERVICE_NAMES: dict[int, tuple[str, str]] = {
    0x10: ("تبديل الجلسة التشخيصية", "DiagnosticSessionControl"),
    0x11: ("إعادة تشغيل الوحدة", "ECUReset"),
    0x14: ("مسح الأعطال", "ClearDiagnosticInformation"),
    0x19: ("قراءة أعطال الوحدة", "ReadDTCInformation"),
    0x22: ("قراءة معرف بيانات", "ReadDataByIdentifier"),
    0x27: ("طلب/فك حماية الوصول", "SecurityAccess"),
    0x2E: ("كتابة معرف بيانات", "WriteDataByIdentifier"),
    0x2F: ("التحكم بالمخارج", "InputOutputControlByIdentifier"),
    0x31: ("تشغيل روتين معايرة", "RoutineControl"),
    0x3E: ("إبقاء الجلسة نشطة", "TesterPresent"),
}

STANDARD_ID_DIDS: dict[int, str] = {
    0xF190: "vin",
    0xF186: "active_session",
    0xF187: "part_number",
    0xF188: "oem_sw_number",
    0xF189: "oem_sw_version",
    0xF18C: "serial_number",
    0xF191: "hardware_version",
    0xF195: "software_version",
    0xF197: "system_name",
    0xF19E: "odx_file_id",
}

DEFAULT_ECU_TARGETS: tuple[dict[str, str], ...] = (
    {"module_id": "ECM", "name": "Engine Control Module", "tx_id": "7E0", "rx_id": "7E8", "bus": "HS-CAN"},
    {"module_id": "TCM", "name": "Transmission Control Module", "tx_id": "7E1", "rx_id": "7E9", "bus": "HS-CAN"},
    {"module_id": "IBU", "name": "Integrated Body / Smart Junction", "tx_id": "7A0", "rx_id": "7A8", "bus": "HS-CAN"},
    {"module_id": "BCM", "name": "Body Control Module", "tx_id": "726", "rx_id": "72E", "bus": "HS-CAN"},
    {"module_id": "IPC", "name": "Instrument Panel Cluster", "tx_id": "720", "rx_id": "728", "bus": "HS-CAN"},
    {"module_id": "ABS", "name": "ABS / ESC Module", "tx_id": "760", "rx_id": "768", "bus": "HS-CAN"},
    {"module_id": "SRS", "name": "Airbag / Occupant Control (ACU)", "tx_id": "7D2", "rx_id": "7DA", "bus": "HS-CAN"},
    {"module_id": "HVAC", "name": "Climate Control Module", "tx_id": "733", "rx_id": "73B", "bus": "MS-CAN"},
)


class UdsTransportError(RuntimeError):
    """Raised on serial/ELM327 communication failure or bus timeout."""


class UdsNegativeResponse(RuntimeError):
    """Raised when the ECU returns ISO-14229 0x7F <sid> <nrc>."""

    def __init__(self, service_id: int, nrc: int):
        self.service_id = service_id
        self.nrc = nrc
        ar, en = NRC_NAMES.get(nrc, ("رفض غير موثق من الوحدة", f"unknownNRC_0x{nrc:02X}"))
        super().__init__(f"UDS 0x7F for SID 0x{service_id:02X}: NRC 0x{nrc:02X} ({en} — {ar})")


class UdsResponsePending(UdsTransportError):
    """The module said 0x7F <sid> 0x78 (still working) and no final answer arrived in time.

    The request may or may not have taken effect. Callers read the state back before deciding
    anything and never resend the request on this error.
    """


class UdsTransport(Protocol):
    def open(self) -> None: ...
    def close(self) -> None: ...
    def set_target(self, tx_id: str, rx_id: str) -> None: ...
    def transceive(self, payload: bytes) -> bytes: ...


def _validate_can_id(can_id: str) -> str:
    clean = can_id.strip().upper().removeprefix("0X")
    if not _HEX_ID_RE.match(clean):
        raise ValueError(f"معرف CAN غير صالح (يلزم 3 خانات Hex): {can_id!r}")
    return clean


def _mask_vin(raw: str) -> str:
    clean = "".join(ch for ch in raw.strip() if ch.isprintable())
    if len(clean) >= 11:
        return clean[:8] + "***" + clean[-4:]
    return clean


def _decode_ascii_did(data: bytes) -> str:
    text = data.replace(b"\x00", b"").decode("ascii", errors="replace").strip()
    return text or data.hex().upper()


def decode_ascii_did(data: bytes) -> str:
    """Decode an identity DID (F187, F195 and the like) exactly as the module scan does."""
    return _decode_ascii_did(data)


def _is_response_pending(frame: bytes) -> bool:
    return len(frame) >= 4 and frame[0] == 0x03 and frame[1] == 0x7F and frame[3] == 0x78


def decode_dtc_bytes(raw3: bytes) -> str:
    """Decode a 3-byte UDS ISO-15031/J2012 DTC identifier (e.g. P0420-00)."""
    if len(raw3) < 2:
        return raw3.hex().upper()
    system_chars = ("P", "C", "B", "U")
    prefix = system_chars[(raw3[0] >> 6) & 0x03]
    digit1 = (raw3[0] >> 4) & 0x03
    code = f"{prefix}{digit1}{raw3[0] & 0x0F:X}{raw3[1]:02X}"
    if len(raw3) >= 3 and raw3[2] != 0:
        return f"{code}-{raw3[2]:02X}"
    return code


def _parse_voltage_v(lines: list[str]) -> float | None:
    text = " ".join(lines)
    m = re.search(r"(\d{1,2}(?:\.\d{1,2})?)\s*V?", text, re.IGNORECASE)
    if not m:
        return None
    val = float(m.group(1))
    return val if 5.0 <= val <= 32.0 else None


def parse_elm_can_lines(lines: list[str], expected_rx: str) -> bytes:
    """Reassemble ISO-TP single-frame or multi-frame hex lines from an ELM327 (ATH1) response."""
    rx = _validate_can_id(expected_rx)
    frames: list[bytes] = []
    for raw_line in lines:
        tokens = raw_line.strip().split()
        if not tokens:
            continue
        joined = "".join(tokens).upper()
        if any(err in joined for err in ("NODATA", "CANERROR", "UNABLETOCONNECT", "BUSINIT", "STOPPED", "ERROR")):
            raise UdsTransportError(f"ELM327 error: {raw_line.strip()}")
        if joined == "?":
            raise UdsTransportError("ELM327 rejected command ('?')")
        if tokens[0].upper() == rx and len(tokens) > 1:
            hex_part = "".join(tokens[1:])
        elif re.fullmatch(r"[0-9A-Fa-f]{3}[0-9A-Fa-f]+", joined) and joined.startswith(rx):
            hex_part = joined[3:]
        else:
            continue
        if len(hex_part) % 2 != 0 or not re.fullmatch(r"[0-9A-Fa-f]+", hex_part):
            continue
        frames.append(bytes.fromhex(hex_part))

    if not frames:
        raise UdsTransportError(f"لا يوجد رد من الوحدة {rx} (NO DATA).")
    final = [frame for frame in frames if not _is_response_pending(frame)]
    if not final:
        raise UdsResponsePending(
            f"الوحدة {rx} ردت إنها لسه بتنفذ (0x78) ومفيش رد نهائي وصل. النتيجة مش معروفة لحد ما تتقري."
        )
    frames = final

    first = frames[0]
    pci_type = (first[0] >> 4) & 0x0F
    if pci_type == 0:
        length = first[0] & 0x0F
        if length == 0 or length > 7 or len(first) < length + 1 or len(frames) != 1:
            raise UdsTransportError("Incomplete or unexpected single-frame response.")
        return first[1 : 1 + length]
    if pci_type == 1 and len(first) >= 3:
        total_len = ((first[0] & 0x0F) << 8) | first[1]
        assembled = bytearray(first[2:])
        for index, frame in enumerate(frames[1:], 1):
            if frame[0] != (0x20 | (index % 16)) or len(frame) < 2 or len(assembled) >= total_len:
                raise UdsTransportError("Unexpected ISO-TP continuation.")
            assembled.extend(frame[1:])
        if total_len <= 7 or len(assembled) < total_len:
            raise UdsTransportError("Incomplete ISO-TP response.")
        return bytes(assembled[:total_len])
    raise UdsTransportError(f"إطار ISO-TP غير متوقع: 0x{first[0]:02X}")


ELM327_READ_SERVICES = frozenset({0x19, 0x22})
# An ELM327 formats one CAN single frame per request, so at most 7 UDS bytes. A longer request is
# sent frame by frame with auto-formatting off (Elm327Transport._send_long, ISO 15765-2 multi-frame).
ELM327_MAX_REQUEST_BYTES = 7
ISO_TP_PAD = 0xAA          # fills a frame we build to 8 bytes; ISO 15765-2 leaves the value free
_FC_WAIT_LIMIT = 3         # flow-control "wait" frames accepted before giving up
_SINGLE_USE_SERVICES = frozenset({0x11, 0x2E, 0x2F, 0x31})


@dataclass
class LiveWritePermit:
    """A short window, opened by the coding executor, in which a real adapter may send changes.

    Outside a permit the adapter only reads (0x19, 0x22). Inside one, only the frames the executor
    listed may pass: the session frame, the exact write frame, an optional reset, a 0x27 seed or key
    for the listed security level, and tester-present. Write, routine, output-control and reset
    frames pass once each, so a command is never repeated without a fresh read and check.
    """

    port: str
    tx_id: str
    rx_id: str
    frames: frozenset[bytes]
    security_level: int | None = None
    expires_at: float = 0.0
    used: set[bytes] = field(default_factory=set)

    def refusal(self, port: str, tx_id: str, rx_id: str, payload: bytes) -> str | None:
        """Why this payload may not be sent now, or None when it may."""
        if time.monotonic() > self.expires_at:
            return "انتهت مهلة إذن الكتابة، ومفيش أمر اتبعت. اعمل معاينة جديدة."
        if (port, tx_id, rx_id) != (self.port, self.tx_id, self.rx_id):
            return "إذن الكتابة ده لوحدة تانية أو منفذ تاني، ومفيش أمر اتبعت."
        sid = payload[0]
        if sid == 0x3E:
            return None
        if (sid == 0x27 and self.security_level is not None and len(payload) >= 2
                and payload[1] in (self.security_level, self.security_level + 1)):
            return None
        if payload not in self.frames:
            return f"الأمر 0x{sid:02X} مش من الإجراء اللي اتعمله معاينة، ومفيش أمر اتبعت."
        if sid in _SINGLE_USE_SERVICES and payload in self.used:
            return "الأمر ده اتبعت مرة في نفس الإذن. مفيش تكرار من غير قراءة وتحقق جديد."
        return None


class Elm327Transport:
    """Real pyserial ELM327 CAN/UDS transport.

    It reads freely (0x19, 0x22). Anything that changes the module goes out only inside a
    LiveWritePermit that the coding executor opens after checking the module and its value.
    """

    def __init__(self, port: str, baudrate: int = 38400, timeout_s: float = 1.5, serial_factory=None):
        self.checkpoint = lambda: None
        self.write_permit: LiveWritePermit | None = None
        self.port = port
        self.baudrate = baudrate
        self.timeout_s = timeout_s
        self._serial_factory = serial_factory
        self._ser = None
        self._tx_id = "7E0"
        self._rx_id = "7E8"

    def open(self) -> None:
        from core.data_sources.serial_connection import SerialConnectionError, serial_port_lease
        lease = serial_port_lease(self.port)
        try:
            lease.__enter__()
        except SerialConnectionError as exc:
            raise UdsTransportError(str(exc)) from exc
        self._lease = lease
        try:
            if self._serial_factory is None:
                import serial
                self._ser = serial.Serial(self.port, baudrate=self.baudrate, timeout=0.15, write_timeout=self.timeout_s)
            else:
                self._ser = self._serial_factory(self.port, baudrate=self.baudrate, timeout=self.timeout_s)
            for cmd in ("ATZ", "ATE0", "ATL0", "ATS0", "ATH1", "ATAT1", "ATST64", "ATSP6"):
                self._at(cmd)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        try:
            if self._ser is not None:
                self._ser.close()
        finally:
            self._ser = None
            lease = getattr(self, "_lease", None)
            self._lease = None
            if lease is not None:
                lease.__exit__(None, None, None)

    def _read_until_prompt(self) -> list[str]:
        if self._ser is None:
            raise UdsTransportError("المنفذ غير مفتوح.")
        buf = bytearray()
        deadline = time.monotonic() + max(0.5, self.timeout_s * 3)
        while time.monotonic() < deadline:
            self.checkpoint()
            chunk = self._ser.read(max(1, min(256, getattr(self._ser, "in_waiting", 0)))) if self._serial_factory is None else self._ser.read(256)
            if chunk:
                buf.extend(chunk)
                if _PROMPT in buf:
                    break
            else:
                time.sleep(0.01)
        if _PROMPT not in buf:
            raise UdsTransportError("انتهت مهلة انتظار استجابة ELM327.")
        text = buf.split(_PROMPT, 1)[0].decode("ascii", errors="replace")
        return [line.strip() for line in text.replace("\r", "\n").splitlines() if line.strip()]

    def _at(self, cmd: str) -> list[str]:
        if self._ser is None:
            raise UdsTransportError("المنفذ غير مفتوح.")
        self._ser.reset_input_buffer()
        self._ser.write((cmd + "\r").encode("ascii"))
        lines = self._read_until_prompt()
        if any(line == "?" for line in lines):
            raise UdsTransportError(f"رفض المحوّل الأمر {cmd}")
        return lines

    def set_target(self, tx_id: str, rx_id: str) -> None:
        self._tx_id = _validate_can_id(tx_id)
        self._rx_id = _validate_can_id(rx_id)
        if self._ser is not None:
            self._at(f"ATSH {self._tx_id}")
            self._at(f"ATCRA {self._rx_id}")

    def transceive(self, payload: bytes) -> bytes:
        if self._ser is None:
            raise UdsTransportError("المنفذ غير مفتوح.")
        if not payload or len(payload) > 4095:
            raise ValueError("طول رسالة UDS غير صالح.")
        if payload[0] not in ELM327_READ_SERVICES:
            permit = self.write_permit
            reason = (
                "اتصال ELM327 الحالي مخصص لقراءة الهوية والبيانات والأكواد، إلا جوه إذن كتابة من معاينة مؤكدة."
                if permit is None else permit.refusal(self.port, self._tx_id, self._rx_id, payload)
            )
            if reason:
                raise UdsTransportError(reason)
            if payload[0] in _SINGLE_USE_SERVICES:
                permit.used.add(payload)
        if len(payload) > ELM327_MAX_REQUEST_BYTES:
            return self._send_long(payload)
        self._ser.reset_input_buffer()
        self._ser.write((payload.hex().upper() + "\r").encode("ascii"))
        lines = self._read_until_prompt()
        return parse_elm_can_lines(lines, self._rx_id)

    def _raw_frame(self, frame: bytes) -> list[str]:
        """Send one CAN frame as given (auto-formatting off), padded to 8 bytes."""
        self._ser.reset_input_buffer()
        padded = frame + bytes([ISO_TP_PAD]) * (8 - len(frame))
        self._ser.write((padded.hex().upper() + "\r").encode("ascii"))
        lines = self._read_until_prompt()
        joined = "".join("".join(lines).split()).upper()
        if joined == "?" or any(err in joined for err in ("CANERROR", "BUFFERFULL", "BUSERROR", "STOPPED", "ERROR")):
            raise UdsTransportError(f"ELM327 error: {' '.join(lines)}")
        return lines

    def _flow_control(self, lines: list[str]) -> tuple[int, float]:
        """(block size, separation time in seconds) from the module's flow-control frame. "Wait" frames that the
        adapter showed before it are skipped (up to _FC_WAIT_LIMIT); a module that only says wait is a failure."""
        waits = 0
        for line in lines:
            tokens = "".join(line.split()).upper()
            if not tokens.startswith(self._rx_id) or len(tokens) < len(self._rx_id) + 6:
                continue
            data = bytes.fromhex(tokens[len(self._rx_id):len(self._rx_id) + 6])
            if data[0] >> 4 != 3:
                continue
            flag = data[0] & 0x0F
            if flag == 1:
                waits += 1
                if waits > _FC_WAIT_LIMIT:
                    break
                continue
            if flag != 0:
                raise UdsTransportError("الوحدة رفضت طول الرسالة (overflow)، ومفيش أمر اتنفذ لأن الرسالة ما كملتش.")
            st = data[2]
            sep = st / 1000 if st <= 0x7F else (st - 0xF0) / 10000 if 0xF1 <= st <= 0xF9 else 0.127
            return data[1], sep
        if waits:
            raise UdsTransportError("الوحدة فضلت تقول استنى، ومفيش أمر اتنفذ لأن الرسالة ما كملتش.")
        raise UdsTransportError("الوحدة ما ردتش بإذن تكملة الرسالة الطويلة، ومفيش أمر اتنفذ لأن الرسالة ما كملتش.")

    def _send_long(self, payload: bytes) -> bytes:
        """A request longer than one frame (ISO 15765-2): the first frame, the module's flow control, then the
        consecutive frames, with auto-formatting off. Only the frame that ends a block or the message waits for
        an answer. Auto-formatting and answers are switched back on whatever happens. If the message stops
        before its last frame, the module discards it; after the last frame the result is read from its answer."""
        try:
            self._at("ATCAF0")
        except UdsTransportError as exc:
            raise UdsTransportError("المحوّل ده ما بيقبلش إرسال رسالة طويلة (ATCAF0)، ومفيش أمر اتبعت.") from exc
        answers_on = True
        try:
            n = len(payload)
            lines = self._raw_frame(bytes([0x10 | (n >> 8), n & 0xFF]) + payload[:6])
            control = self._flow_control(lines)
            chunks = [payload[i:i + 7] for i in range(6, n, 7)]
            index = 0
            while True:
                block, sep = control
                sent = 0
                while index < len(chunks):
                    frame = bytes([0x20 | ((index + 1) % 16)]) + chunks[index]
                    index += 1
                    sent += 1
                    ends = index == len(chunks) or (block and sent == block)
                    if ends != answers_on:
                        self._at("ATR1" if ends else "ATR0")
                        answers_on = ends
                    lines = self._raw_frame(frame)
                    if index == len(chunks):
                        return parse_elm_can_lines(lines, self._rx_id)
                    if ends:
                        control = self._flow_control(lines)
                        break
                    if sep:
                        time.sleep(sep)
        finally:
            for cmd in (() if answers_on else ("ATR1",)) + ("ATCAF1",):
                try:
                    self._at(cmd)
                except UdsTransportError:
                    pass

    def read_voltage(self) -> float | None:
        """Read OBD pin-16 battery voltage via ATRV before any coding session."""
        try:
            return _parse_voltage_v(self._at("ATRV"))
        except UdsTransportError:
            return None

    def probe_adapter(self) -> dict:
        """Probe adapter firmware (ATI / AT@1 / STI) and battery voltage (ATRV)."""
        ati_lines: list[str] = []
        at1_lines: list[str] = []
        sti_lines: list[str] = []
        try:
            ati_lines = self._at("ATI")
        except UdsTransportError:
            pass
        try:
            at1_lines = self._at("AT@1")
        except UdsTransportError:
            pass
        try:
            sti_lines = self._at("STI")
        except UdsTransportError:
            pass

        ati = " ".join(ati_lines).strip()
        at1 = " ".join(at1_lines).strip()
        sti = " ".join(sti_lines).strip()
        voltage_v = self.read_voltage()

        upper_all = f"{ati} {at1} {sti}".upper()
        if not any(tag in upper_all for tag in ("ELM", "STN", "OBDLINK", "VLINK")):
            raise UdsTransportError("تعذر التحقق من هوية محول OBD على المنفذ.")
        stn_chip = "STN" in upper_all
        can_fd_supported = None  # The classic CAN session does not test CAN FD.
        clone_suspect = (not stn_chip) and ("V2.1" in upper_all or (bool(ati) and not at1))
        if stn_chip:
            chip_family = sti or ati
        elif clone_suspect:
            chip_family = "ELM327 Clone (buffer/timing limited)"
        else:
            chip_family = ati or "Unknown"

        warnings: list[str] = []
        if voltage_v is not None and voltage_v < MIN_CODING_VOLTAGE_V:
            warnings.append(f"فولت البطارية منخفض ({voltage_v:.1f}V < {MIN_CODING_VOLTAGE_V}V) — ممنوع الكتابة لتجنب تلف الوحدة.")
        if clone_suspect:
            warnings.append("تحذير: المحول يبدو نسخة مقلدة/محدودة البافر (ELM v2.1 أو بلا AT@1)؛ قد تسقط رسائل UDS الطويلة.")
        if not can_fd_supported:
            warnings.append("لم يُختبر دعم CAN-FD في هذا الاتصال.")

        return {
            "is_simulator": False,
            "ati": ati or None,
            "at1": at1 or None,
            "sti": sti or None,
            "chip_family": chip_family,
            "stn_chip": stn_chip,
            "clone_suspect": clone_suspect,
            "can_fd_supported": can_fd_supported,
            "voltage_v": voltage_v,
            "voltage_ok": voltage_v is not None and voltage_v >= MIN_CODING_VOLTAGE_V,
            "warnings": warnings,
        }


@dataclass
class SimulatedEcuState:
    module_id: str
    tx_id: str
    rx_id: str
    dids: dict[int, bytes] = field(default_factory=dict)
    requires_extended_for_write: bool = True
    requires_security_dids: set[int] = field(default_factory=set)
    unlocked: bool = False
    active_session: int = 0x01
    routines: dict[int, bytes] = field(default_factory=dict)
    io_states: dict[int, bytes] = field(default_factory=dict)
    dtcs: list[tuple[bytes, int]] = field(default_factory=list)
    security_seed: bytes = b"\x12\x34\x56\x78"
    security_attempts: int = 0
    reset_count: int = 0


def _sim_compute_test_key(seed: bytes) -> bytes:
    """Deterministic simulator-only 0x27 seed->key helper (never used for real cars)."""
    mask = b"\xAA\x55\x12\x34"
    return bytes(b ^ mask[i % len(mask)] for i, b in enumerate(seed))


def build_default_simulated_ecus() -> list[SimulatedEcuState]:
    """Create protocol-level simulated ECUs for offline UDS testing (never touches a real car)."""
    return [
        SimulatedEcuState(
            module_id="ECM",
            tx_id="7E0",
            rx_id="7E8",
            dids={
                0xF190: b"SIM00000000000001",
                0xF186: b"\x01",
                0xF187: b"39110-2E000",
                0xF188: b"39110-SIM-SW",
                0xF189: b"SIM-1.0",
                0xF18C: b"SN-ECM-SIM-001",
                0xF191: b"SIM-ECM-HW-1",
                0xF195: b"SIM-ECM-SW-1.0",
                0xF197: b"SIM-ENGINE-2.0",
                0xF19E: b"EV_ECM20_SIM",
            },
            routines={0xFF00: b"\x00\x01"},
        ),
        SimulatedEcuState(
            module_id="IBU",
            tx_id="7A0",
            rx_id="7A8",
            dids={
                0xF190: b"SIM00000000000001",
                0xF186: b"\x01",
                0xF187: b"95400-D9000-SIM",
                0xF188: b"95400-SIM-SW",
                0xF189: b"SIM-2.1",
                0xF18C: b"SN-IBU-SIM-002",
                0xF191: b"SIM-IBU-HW-2",
                0xF195: b"SIM-IBU-SW-2.1",
                0xF197: b"SIM-BODY-IBU",
                0xF19E: b"EV_IBU_SIM",
                0x0101: b"\x00",  # Demo simulated welcome lighting state: 0x00=off, 0x01=on
                0x0102: b"\x01\x04\x00\x02",  # Multi-byte simulated IBU variant block
            },
            routines={0x0201: b"\x01"},
            io_states={0x5001: b"\x00"},
        ),
        SimulatedEcuState(
            module_id="BCM",
            tx_id="726",
            rx_id="72E",
            dids={
                0xF190: b"SIM00000000000001",
                0xF186: b"\x01",
                0xF187: b"SIM-BCM-726",
                0xF189: b"SIM-3.0",
                0xF191: b"SIM-BCM-HW-3",
                0xF195: b"SIM-BCM-SW-3.0",
                0xF197: b"SIM-BCM-CENTRAL",
                0xF19E: b"EV_BCM_SIM",
                0xDE00: b"\x07\x48\x00\x19",  # 4-byte simulated Byte/Bit long-coding block
            },
        ),
        SimulatedEcuState(
            module_id="IPC",
            tx_id="720",
            rx_id="728",
            dids={
                0xF190: b"SIM00000000000001",
                0xF186: b"\x01",
                0xF187: b"SIM-IPC-720",
                0xF189: b"SIM-1.4",
                0xF191: b"SIM-IPC-HW-1",
                0xF195: b"SIM-IPC-SW-1.4",
                0xF197: b"SIM-CLUSTER-IPC",
            },
        ),
    ]


class SimulatedUdsTransport:
    """In-memory ISO-14229 ECU simulator speaking real CAN-framed hex over the UdsTransport interface."""

    def __init__(self, ecus: list[SimulatedEcuState] | None = None):
        self.ecus = {(_validate_can_id(e.tx_id), _validate_can_id(e.rx_id)): e for e in (ecus or build_default_simulated_ecus())}
        self._opened = False
        self._tx_id = "7E0"
        self._rx_id = "7E8"

    def open(self) -> None:
        self._opened = True

    def close(self) -> None:
        self._opened = False
        for ecu in self.ecus.values():
            ecu.active_session = 0x01
            ecu.unlocked = False
            ecu.security_attempts = 0
            if 0xF186 in ecu.dids:
                ecu.dids[0xF186] = b"\x01"

    def set_target(self, tx_id: str, rx_id: str) -> None:
        self._tx_id = _validate_can_id(tx_id)
        self._rx_id = _validate_can_id(rx_id)

    def probe_adapter(self) -> dict:
        return {
            "is_simulator": True,
            "ati": "SIM-ELM327 v1.5 (ISO-14229 Offline Simulator)",
            "at1": "AutoGuard UDS Protocol Simulator",
            "sti": "SIM-STN2120 (Virtual Multi-Frame)",
            "chip_family": "UDS Simulator (Virtual CAN)",
            "stn_chip": True,
            "clone_suspect": False,
            "can_fd_supported": True,
            "voltage_v": 12.6,
            "voltage_ok": True,
            "warnings": [],
        }

    def _encode_elm_lines(self, rx_id: str, uds: bytes) -> list[str]:
        if len(uds) <= 7:
            frame = bytes([len(uds)]) + uds
            return [f"{rx_id} " + " ".join(f"{b:02X}" for b in frame)]
        total = len(uds)
        ff = bytes([0x10 | ((total >> 8) & 0x0F), total & 0xFF]) + uds[:6]
        lines = [f"{rx_id} " + " ".join(f"{b:02X}" for b in ff)]
        pos = 6
        seq = 1
        while pos < total:
            chunk = uds[pos : pos + 7]
            cf = bytes([0x20 | (seq & 0x0F)]) + chunk
            lines.append(f"{rx_id} " + " ".join(f"{b:02X}" for b in cf))
            pos += 7
            seq = (seq + 1) & 0x0F
        return lines

    def transceive(self, payload: bytes) -> bytes:
        if not self._opened:
            raise UdsTransportError("المحاكي غير متصل.")
        ecu = self.ecus.get((self._tx_id, self._rx_id))
        if ecu is None:
            raise UdsTransportError(f"لا يوجد رد من الوحدة {self._rx_id} (NO DATA).")
        sid = payload[0]
        if sid == 0x10 and len(payload) >= 2:
            session = payload[1]
            if session not in (0x01, 0x02, 0x03):
                resp = bytes([0x7F, sid, 0x12])
            else:
                ecu.active_session = session
                if 0xF186 in ecu.dids:
                    ecu.dids[0xF186] = bytes([session])
                resp = bytes([0x50, session, 0x00, 0x32, 0x01, 0xF4])
        elif sid == 0x11 and len(payload) >= 2:
            reset_type = payload[1]
            if reset_type not in (0x01, 0x02, 0x03, 0x04):
                resp = bytes([0x7F, sid, 0x12])
            else:
                ecu.active_session = 0x01
                ecu.unlocked = False
                ecu.reset_count += 1
                if 0xF186 in ecu.dids:
                    ecu.dids[0xF186] = b"\x01"
                resp = bytes([0x51, reset_type])
        elif sid == 0x19 and len(payload) >= 3:
            sub = payload[1]
            mask = payload[2]
            if sub != 0x02:
                resp = bytes([0x7F, sid, 0x12])
            else:
                out = bytearray([0x59, sub, 0xFF])
                for raw3, st in ecu.dtcs:
                    if st & mask:
                        out.extend(raw3[:3].ljust(3, b"\x00"))
                        out.append(st)
                resp = bytes(out)
        elif sid == 0x14 and len(payload) == 4:
            ecu.dtcs.clear()
            resp = bytes([0x54])
        elif sid == 0x27 and len(payload) >= 2:
            sub = payload[1]
            if ecu.active_session == 0x01:
                resp = bytes([0x7F, sid, 0x7F])
            elif sub % 2 == 1:  # requestSeed
                resp = bytes([0x67, sub]) + (b"\x00\x00\x00\x00" if ecu.unlocked else ecu.security_seed)
            else:  # sendKey
                if ecu.security_attempts >= 3:
                    resp = bytes([0x7F, sid, 0x36])
                elif payload[2:] == _sim_compute_test_key(ecu.security_seed):
                    ecu.unlocked = True
                    ecu.security_attempts = 0
                    resp = bytes([0x67, sub])
                else:
                    ecu.security_attempts += 1
                    resp = bytes([0x7F, sid, 0x36 if ecu.security_attempts >= 3 else 0x35])
        elif sid == 0x3E:
            resp = bytes([0x7E, payload[1] if len(payload) > 1 else 0x00])
        elif sid == 0x22 and len(payload) == 3:
            did = (payload[1] << 8) | payload[2]
            if did in ecu.dids:
                resp = bytes([0x62, payload[1], payload[2]]) + ecu.dids[did]
            else:
                resp = bytes([0x7F, sid, 0x31])
        elif sid == 0x2E and len(payload) >= 4:
            did = (payload[1] << 8) | payload[2]
            if ecu.requires_extended_for_write and ecu.active_session != 0x03:
                resp = bytes([0x7F, sid, 0x7F])
            elif did in ecu.requires_security_dids and not ecu.unlocked:
                resp = bytes([0x7F, sid, 0x33])
            elif did not in ecu.dids:
                resp = bytes([0x7F, sid, 0x31])
            else:
                ecu.dids[did] = payload[3:]
                resp = bytes([0x6E, payload[1], payload[2]])
        elif sid == 0x31 and len(payload) >= 4:
            sub = payload[1]
            rid = (payload[2] << 8) | payload[3]
            if ecu.active_session != 0x03:
                resp = bytes([0x7F, sid, 0x7F])
            elif rid not in ecu.routines:
                resp = bytes([0x7F, sid, 0x31])
            else:
                resp = bytes([0x71, sub, payload[2], payload[3]]) + ecu.routines[rid]
        elif sid == 0x2F and len(payload) >= 4:
            ioid = (payload[1] << 8) | payload[2]
            opt = payload[3]
            if ecu.active_session != 0x03:
                resp = bytes([0x7F, sid, 0x7F])
            elif ioid not in ecu.io_states:
                resp = bytes([0x7F, sid, 0x31])
            else:
                if opt == 0x00:  # returnControlToECU
                    ecu.io_states[ioid] = b"\x00"
                elif opt == 0x03 and len(payload) >= 5:  # shortTermAdjustment
                    ecu.io_states[ioid] = payload[4:]
                resp = bytes([0x6F, payload[1], payload[2], opt]) + ecu.io_states[ioid]
        else:
            resp = bytes([0x7F, sid, 0x11])

        lines = self._encode_elm_lines(self._rx_id, resp)
        return parse_elm_can_lines(lines, self._rx_id)


class UdsClient:
    """ISO-14229 client handling positive responses, 0x7F negative responses, and live frame tracing."""

    def __init__(self, transport: UdsTransport, trace_hook: Callable[[dict], None] | None = None):
        self.transport = transport
        self.trace_hook = trace_hook
        self._tx_id = "7E0"
        self._rx_id = "7E8"

    def __enter__(self) -> UdsClient:
        self.transport.open()
        return self

    def __exit__(self, *_args) -> None:
        self.transport.close()

    def target(self, tx_id: str, rx_id: str) -> None:
        self._tx_id = _validate_can_id(tx_id)
        self._rx_id = _validate_can_id(rx_id)
        self.transport.set_target(tx_id, rx_id)

    def _emit_trace(self, payload: bytes, resp: bytes | None, ok: bool, nrc: int | None, detail: str) -> None:
        if self.trace_hook is None:
            return
        sid = payload[0]
        ar_name, en_name = SERVICE_NAMES.get(sid, (f"خدمة 0x{sid:02X}", f"SID_0x{sid:02X}"))
        private = sid == 0x27 or (sid == 0x22 and payload[1:3] in (bytes.fromhex("F190"), bytes.fromhex("F18C")))
        self.trace_hook({
            "tx_id": self._tx_id,
            "rx_id": self._rx_id,
            "sid": f"0x{sid:02X}",
            "service_ar": ar_name,
            "service_en": en_name,
            "req_hex": "[redacted]" if private else payload.hex(" ").upper(),
            "resp_hex": "[redacted]" if private else (resp.hex(" ").upper() if resp else "—"),
            "ok": ok,
            "nrc": f"0x{nrc:02X}" if nrc is not None else None,
            "detail": "[redacted]" if private else detail,
        })

    def request(self, payload: bytes) -> bytes:
        try:
            resp = self.transport.transceive(payload)
        except UdsTransportError as exc:
            self._emit_trace(payload, None, False, None, str(exc))
            raise
        if not resp:
            self._emit_trace(payload, b"", False, None, "Empty response")
            raise UdsTransportError("استجابة فارغة من الوحدة.")
        req_sid = payload[0]
        if resp[0] == 0x7F and len(resp) >= 3:
            err = UdsNegativeResponse(resp[1], resp[2])
            self._emit_trace(payload, resp, False, resp[2], str(err))
            raise err
        if resp[0] != (req_sid + 0x40):
            self._emit_trace(payload, resp, False, None, f"Unexpected response {resp.hex()}")
            raise UdsTransportError(f"رد غير متوقع للخدمة 0x{req_sid:02X}: {resp.hex()}")
        self._emit_trace(payload, resp, True, None, "Positive response")
        return resp

    def diagnostic_session(self, session: int = 0x03) -> bytes:
        return self.request(bytes([0x10, session]))

    def ecu_reset(self, reset_type: int = 0x02) -> bytes:
        return self.request(bytes([0x11, reset_type]))

    def tester_present(self) -> bytes:
        return self.request(bytes([0x3E, 0x00]))

    def read_did(self, did: int) -> bytes:
        resp = self.request(bytes([0x22, (did >> 8) & 0xFF, did & 0xFF]))
        if len(resp) < 3:
            raise UdsTransportError("طول استجابة 0x62 غير كافٍ.")
        return resp[3:]

    def read_dids_bulk(self, dids: list[int]) -> dict[int, bytes]:
        out: dict[int, bytes] = {}
        for did in dids:
            try:
                out[did] = self.read_did(did)
            except (UdsNegativeResponse, UdsTransportError):
                continue
        return out

    def write_did(self, did: int, data: bytes) -> bytes:
        if not data:
            raise ValueError("بيانات الكتابة لا يمكن أن تكون فارغة.")
        return self.request(bytes([0x2E, (did >> 8) & 0xFF, did & 0xFF]) + data)

    def read_dtc_info(self, status_mask: int = 0x0F) -> list[dict]:
        resp = self.request(bytes([0x19, 0x02, status_mask]))
        dtcs: list[dict] = []
        if len(resp) < 3 or resp[1] != 2 or (len(resp) - 3) % 4:
            raise UdsTransportError("Incomplete DTC response.")
        body = resp[3:]
        for i in range(0, len(body) - 3, 4):
            raw3 = body[i : i + 3]
            st = body[i + 3]
            dtcs.append({"code": decode_dtc_bytes(raw3), "status": f"0x{st:02X}", "active": bool(st & 0x09)})
        return dtcs

    def clear_dtcs(self, group: int = 0xFFFFFF) -> bytes:
        return self.request(bytes([0x14, (group >> 16) & 0xFF, (group >> 8) & 0xFF, group & 0xFF]))

    def security_access_seed(self, level: int = 0x01) -> bytes:
        resp = self.request(bytes([0x27, level]))
        return resp[2:] if len(resp) > 2 else b""

    def security_access_key(self, level: int = 0x01, key: bytes = b"") -> bytes:
        return self.request(bytes([0x27, level + 1]) + key)

    def routine_control(self, subfunction: int, rid: int, data: bytes = b"") -> bytes:
        return self.request(bytes([0x31, subfunction, (rid >> 8) & 0xFF, rid & 0xFF]) + data)

    def io_control(self, ioid: int, option: int, state: bytes = b"") -> bytes:
        return self.request(bytes([0x2F, (ioid >> 8) & 0xFF, ioid & 0xFF, option]) + state)


def list_serial_ports() -> list[str]:
    """Return available COM/serial ports cleanly."""
    from core.data_sources.serial_connection import discover_serial_ports
    return list(discover_serial_ports())


def probe_uds_adapter(transport: UdsTransport) -> dict:
    """Open transport cleanly, inspect adapter hardware + ATRV voltage, and close."""
    transport.open()
    try:
        if hasattr(transport, "probe_adapter"):
            return transport.probe_adapter()
        return {
            "is_simulator": isinstance(transport, SimulatedUdsTransport),
            "chip_family": "ELM327/UDS Transport",
            "stn_chip": False,
            "clone_suspect": False,
            "can_fd_supported": False,
            "voltage_v": None,
            "voltage_ok": True,
            "warnings": [],
        }
    finally:
        transport.close()


def _format_session_byte(raw: bytes) -> str:
    if not raw:
        return "—"
    code = raw[0]
    names = {0x01: "0x01 (Default)", 0x02: "0x02 (Programming)", 0x03: "0x03 (Extended)"}
    return names.get(code, f"0x{code:02X}")


def standard_obd_targets() -> tuple[dict[str, str], ...]:
    """Standard 11-bit physical OBD response addresses 7E8..7EF; an address alone cannot name an ECU."""
    return tuple({"module_id": f"ECU-{rx:X}", "name": f"ECU {rx:X}", "tx_id": f"{rx-8:X}",
                  "rx_id": f"{rx:X}", "bus": "CAN"} for rx in range(0x7E8, 0x7F0))


def scan_modules_uds(
    transport: UdsTransport,
    targets: tuple[dict[str, str], ...] = DEFAULT_ECU_TARGETS,
    *,
    mode: str = "live_elm327",
    include_dtcs: bool = True,
    trace_hook: Callable[[dict], None] | None = None,
) -> dict:
    """Strictly read-only multi-ECU identification + DTC scan (0x22 F186..F19E + 0x19 02).

    Never switches out of default session and never sends write/coding frames.
    Output conforms to module_inventory.parse_inventory plus non-mutating module_details/trace.
    """
    if isinstance(transport, SimulatedUdsTransport):
        mode = "uds_simulator"
    elif isinstance(transport, Elm327Transport) and targets is DEFAULT_ECU_TARGETS:
        targets = standard_obd_targets()
    modules: list[dict] = []
    module_details: dict[str, dict] = {}
    trace_log: list[dict] = []

    def _collect_trace(entry: dict) -> None:
        trace_log.append(entry)
        if trace_hook is not None:
            trace_hook(entry)

    vin_masked: str | None = None
    probe_info: dict | None = None
    with UdsClient(transport, trace_hook=_collect_trace) as client:
        if hasattr(transport, "probe_adapter"):
            try:
                probe_info = transport.probe_adapter()
            except UdsTransportError:
                if isinstance(transport, Elm327Transport):
                    raise
                probe_info = None
        for index, t in enumerate(targets):
            if isinstance(transport, Elm327Transport):
                transport.scan_progress = (index, len(targets), t["rx_id"])
                transport.checkpoint()
            client.target(t["tx_id"], t["rx_id"])
            info: dict[str, str] = {}
            any_reply = False
            saw_unsupported = False
            silent_reads = 0
            for did, field_name in STANDARD_ID_DIDS.items():
                try:
                    raw = client.read_did(did)
                    any_reply = True
                    if field_name == "active_session":
                        info[field_name] = _format_session_byte(raw)
                    else:
                        decoded = _decode_ascii_did(raw)
                        if field_name == "vin":
                            vin_masked = vin_masked or _mask_vin(decoded)
                        else:
                            info[field_name] = decoded
                except UdsNegativeResponse as exc:
                    any_reply = True
                    if exc.nrc in (0x11, 0x31, 0x7F):
                        saw_unsupported = True
                except UdsTransportError:
                    silent_reads += 1
                    if isinstance(transport, Elm327Transport) and not any_reply and silent_reads >= 2:
                        break
                    continue
            dtcs: list[dict] = []
            dtc_status = "not_run"
            if any_reply and include_dtcs:
                try:
                    dtcs = client.read_dtc_info()
                    dtc_status = "ok"
                except (UdsNegativeResponse, UdsTransportError):
                    dtc_status = "failed"
            status = "ok" if any_reply and not (saw_unsupported and not info) else ("unsupported" if any_reply else "no_reply")
            caps = [{"id": "read_uds_id", "kind": "identify", "label": "ISO-14229 0x22 Identification"}] if status == "ok" else []
            modules.append({
                "module_id": t["module_id"],
                "name": info.get("system_name") or t["name"],
                "address": f"0x{_validate_can_id(t['rx_id'])}",
                "bus": t.get("bus"),
                "hardware_version": info.get("hardware_version"),
                "software_version": info.get("software_version"),
                "part_number": info.get("part_number"),
                "status": status,
                "capabilities": caps,
            })
            module_details[t["module_id"]] = {
                "tx_id": t["tx_id"],
                "rx_id": t["rx_id"],
                "active_session": info.get("active_session", "—"),
                "oem_sw_number": info.get("oem_sw_number"),
                "oem_sw_version": info.get("oem_sw_version"),
                "serial_number": info.get("serial_number"),
                "odx_file_id": info.get("odx_file_id"),
                "dtc_status": dtc_status,
                "dtc_count": len(dtcs) if dtc_status == "ok" else None,
                "dtcs": dtcs,
            }

    parsed = parse_inventory({
        "schema_version": "module-inventory-v1",
        "read_only": True,
        "vehicle": {"scan_mode": mode, "vin_masked": vin_masked},
        "modules": modules,
    })
    parsed["vin_masked"] = vin_masked
    parsed["scan_mode"] = mode
    parsed["probe"] = probe_info
    parsed["module_details"] = module_details
    parsed["trace"] = trace_log
    return parsed
