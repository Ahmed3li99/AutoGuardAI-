"""ISO-14229 0x27 SecurityAccess providers and UnlockECU/SA2 importer.

Includes pure-Python MIT-licensed security-key algorithms ported from:
- jglim/UnlockECU (MIT License, Copyright 2020 JinGen Lim):
  DaimlerStandardSecurityAlgo, XorAlgo, ArrayReverseAlgo, and db.json schema.
- bri3d/sa2_seed_key (MIT License, Copyright 2022 Brian Ledbetter):
  VAG SA2 bytecode virtual machine (Sa2SeedKey) for .frf/.odx instruction tapes.

For OEM modules whose algorithms are proprietary (e.g., Hyundai/Kia KDS/GDS or
signed Ford SFD/PATS), AutoGuard never fabricates keys; instead it supports
importing verified UnlockECU db.json records or manual TSB/dealer challenge-response.
"""
from __future__ import annotations

import json
import re
from collections import deque
from pathlib import Path

from .coding_bytes import bytes_to_hex, hex_to_bytes


class Sa2SeedKey:
    """VAG SA2 Seed-Key bytecode interpreter (MIT License, Copyright 2022 Brian Ledbetter)."""

    def __init__(self, instruction_tape: bytes | bytearray, seed: int):
        self.instruction_tape = bytes(instruction_tape)
        self.register = seed & 0xFFFFFFFF
        self.carry_flag = 0
        self.instruction_pointer = 0
        self.for_pointers: deque[int] = deque()
        self.for_iterations: deque[int] = deque()

    def _rsl(self) -> None:
        self.carry_flag = self.register & 0x80000000
        self.register = (self.register << 1) & 0xFFFFFFFF
        if self.carry_flag:
            self.register |= 0x1
        self.instruction_pointer += 1

    def _rsr(self) -> None:
        self.carry_flag = self.register & 0x1
        self.register >>= 1
        if self.carry_flag:
            self.register |= 0x80000000
        self.instruction_pointer += 1

    def _u32_operand(self) -> int:
        op = self.instruction_tape[self.instruction_pointer + 1 : self.instruction_pointer + 5]
        if len(op) < 4:
            raise ValueError("تعليمة SA2 ناقصة (تحتاج 4 بايتات).")
        return (op[0] << 24) | (op[1] << 16) | (op[2] << 8) | op[3]

    def _add(self) -> None:
        self.carry_flag = 0
        out = self.register + self._u32_operand()
        if out > 0xFFFFFFFF:
            self.carry_flag = 1
            out &= 0xFFFFFFFF
        self.register = out
        self.instruction_pointer += 5

    def _sub(self) -> None:
        self.carry_flag = 0
        out = self.register - self._u32_operand()
        if out < 0:
            self.carry_flag = 1
            out &= 0xFFFFFFFF
        self.register = out
        self.instruction_pointer += 5

    def _eor(self) -> None:
        self.register ^= self._u32_operand()
        self.instruction_pointer += 5

    def _for_loop(self) -> None:
        count = self.instruction_tape[self.instruction_pointer + 1]
        self.for_iterations.appendleft(count - 1)
        self.instruction_pointer += 2
        self.for_pointers.appendleft(self.instruction_pointer)

    def _next_loop(self) -> None:
        if self.for_iterations and self.for_iterations[0] > 0:
            self.for_iterations[0] -= 1
            self.instruction_pointer = self.for_pointers[0]
        else:
            if self.for_iterations:
                self.for_iterations.popleft()
            if self.for_pointers:
                self.for_pointers.popleft()
            self.instruction_pointer += 1

    def _bcc(self) -> None:
        skip = self.instruction_tape[self.instruction_pointer + 1] + 2
        self.instruction_pointer += skip if self.carry_flag == 0 else 2

    def _bra(self) -> None:
        skip = self.instruction_tape[self.instruction_pointer + 1] + 2
        self.instruction_pointer += skip

    def _finish(self) -> None:
        self.instruction_pointer += 1

    def execute(self, max_steps: int = 50000) -> int:
        instruction_set = {
            0x81: self._rsl,
            0x82: self._rsr,
            0x93: self._add,
            0x84: self._sub,
            0x87: self._eor,
            0x68: self._for_loop,
            0x49: self._next_loop,
            0x4A: self._bcc,
            0x6B: self._bra,
            0x4C: self._finish,
        }
        steps = 0
        while self.instruction_pointer < len(self.instruction_tape):
            steps += 1
            if steps > max_steps:
                raise ValueError("تجاوزت تعليمة SA2 الحد الأقصى للخطوات.")
            opcode = self.instruction_tape[self.instruction_pointer]
            fn = instruction_set.get(opcode)
            if fn is None:
                raise ValueError(f"كود SA2 غير مدعوم: 0x{opcode:02X}")
            fn()
        return self.register


def _param_bytes(parameters: dict[str, object], key: str) -> bytes:
    raw = parameters.get(key)
    if raw is None:
        raise ValueError(f"المعامل {key!r} مفقود لخوارزمية الأمان.")
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw)
    if isinstance(raw, str):
        return hex_to_bytes(raw)
    raise ValueError(f"قيمة غير صالحة للمعامل {key!r}.")


def _normalize_params(raw_params: object) -> dict[str, object]:
    if isinstance(raw_params, dict):
        return dict(raw_params)
    if isinstance(raw_params, list):
        out: dict[str, object] = {}
        for item in raw_params:
            if isinstance(item, dict) and "Key" in item and "Value" in item:
                out[str(item["Key"])] = item["Value"]
        return out
    return {}


def compute_key(
    provider_name: str,
    seed: bytes,
    access_level: int = 0x01,
    parameters: dict[str, object] | list[dict] | None = None,
) -> bytes:
    """Compute a 0x27 key from seed using verified MIT-licensed UnlockECU/SA2 providers."""
    params = _normalize_params(parameters)
    name = provider_name.strip()

    if name == "ArrayReverseAlgo":
        return bytes(reversed(seed))

    if name == "XorAlgo":
        xor_key = _param_bytes(params, "K")
        if len(xor_key) != len(seed):
            raise ValueError(f"XorAlgo يتطلب طول K ({len(xor_key)}) مساويًا لطول Seed ({len(seed)}).")
        return bytes(a ^ b for a, b in zip(seed, xor_key, strict=True))

    if name == "SimulatorXorAlgo":
        # Simulator-only deterministic test key matching uds_client._sim_compute_test_key
        mask = b"\xAA\x55\x12\x34"
        return bytes(b ^ mask[i % len(mask)] for i, b in enumerate(seed))

    if name == "DaimlerStandardSecurityAlgo":
        if len(seed) != 8:
            raise ValueError(f"DaimlerStandardSecurityAlgo يتطلب Seed من 8 بايت (وصل {len(seed)}).")
        k_bytes = _param_bytes(params, "K")
        if len(k_bytes) != 4:
            raise ValueError("DaimlerStandardSecurityAlgo يتطلب المفتاح K من 4 بايت.")
        crypto_key = int.from_bytes(k_bytes, "big")
        k_a = 1103515245
        k_c = 12345
        seed_a = int.from_bytes(seed[:4], "big")
        seed_b = int.from_bytes(seed[4:8], "big")
        inter1 = (k_a * seed_a + k_c) & 0xFFFFFFFFFFFFFFFF
        inter2 = (k_a * seed_b + k_c) & 0xFFFFFFFFFFFFFFFF
        res = (inter1 ^ inter2 ^ crypto_key) & 0xFFFFFFFF
        return res.to_bytes(4, "big")

    if name in ("VolkswagenSA2", "Sa2SeedKey"):
        if len(seed) != 4:
            raise ValueError(f"VolkswagenSA2 يتطلب Seed من 4 بايت (وصل {len(seed)}).")
        tape = _param_bytes(params, "InstructionTape")
        seed_int = int.from_bytes(seed, "big")
        key_int = Sa2SeedKey(tape, seed_int).execute()
        return key_int.to_bytes(4, "big")

    raise ValueError(
        f"مزود الأمان {name!r} غير مدمج في النسخة الحالية (المدعوم: DaimlerStandardSecurityAlgo, VolkswagenSA2, XorAlgo, ArrayReverseAlgo)."
    )


SUPPORTED_PROVIDERS = (
    "DaimlerStandardSecurityAlgo",
    "VolkswagenSA2",
    "Sa2SeedKey",
    "XorAlgo",
    "ArrayReverseAlgo",
    "SimulatorXorAlgo",
)


def parse_unlockecu_db(raw_data: object) -> list[dict]:
    """Validate and normalize an UnlockECU db.json list (keeping only non-empty records)."""
    if not isinstance(raw_data, list) or not raw_data:
        raise ValueError("ملف UnlockECU db.json يجب أن يكون مصفوفة JSON غير فارغة.")
    records: list[dict] = []
    for idx, entry in enumerate(raw_data):
        if not isinstance(entry, dict):
            raise ValueError(f"سجل UnlockECU رقم {idx} غير صالح.")
        ecu = str(entry.get("EcuName") or "").strip()
        provider = str(entry.get("Provider") or "").strip()
        level = entry.get("AccessLevel")
        if not ecu or not provider or not isinstance(level, int):
            continue
        aliases = [str(a).strip() for a in (entry.get("Aliases") or []) if str(a).strip()]
        records.append({
            "ecu_name": ecu,
            "aliases": aliases,
            "access_level": level,
            "seed_length": entry.get("SeedLength"),
            "key_length": entry.get("KeyLength"),
            "provider": provider,
            "origin": str(entry.get("Origin") or ""),
            "parameters": _normalize_params(entry.get("Parameters")),
            "supported": provider in SUPPORTED_PROVIDERS,
        })
    if not records:
        raise ValueError("لم يُعثر على سجلات صالحة داخل ملف UnlockECU.")
    return records


def load_unlockecu_db(path: Path) -> list[dict]:
    """Read and parse an UnlockECU db.json file from disk."""
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return parse_unlockecu_db(data)


def install_unlockecu_db(source_path: Path, store_dir: Path) -> tuple[Path, list[dict]]:
    """Validate an UnlockECU db.json file and store it under AutoGuard's coding packs directory."""
    records = load_unlockecu_db(source_path)
    store_dir.mkdir(parents=True, exist_ok=True)
    dest = store_dir / "unlockecu_db.json"
    dest.write_text(source_path.read_text(encoding="utf-8-sig"), encoding="utf-8")
    return dest, records


def load_installed_unlockecu_db(store_dir: Path) -> list[dict]:
    path = store_dir / "unlockecu_db.json"
    if not path.is_file():
        return []
    try:
        return load_unlockecu_db(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return []


def find_security_records(records: list[dict], ecu_hint: str, access_level: int | None = None) -> list[dict]:
    """Find matching UnlockECU records by ECU name/alias (case-insensitive) and optional level."""
    needle = re.sub(r"[^a-z0-9]", "", ecu_hint.casefold())
    matches: list[dict] = []
    for rec in records:
        if access_level is not None and rec["access_level"] != access_level:
            continue
        names = [rec["ecu_name"], *rec.get("aliases", [])]
        if any(needle and (needle in re.sub(r"[^a-z0-9]", "", n.casefold())) for n in names):
            matches.append(rec)
    return matches


def summarize_unlock_capabilities(records: list[dict]) -> dict:
    total = len(records)
    supported = sum(1 for r in records if r.get("supported"))
    return {
        "total_records": total,
        "supported_records": supported,
        "sample_ecus": sorted({r["ecu_name"] for r in records if r.get("supported")})[:25],
        "format_note": f"{supported}/{total} سجلًا جاهزًا للتنفيذ المباشر (MIT UnlockECU/SA2)." if total else "لا توجد قاعدة محمّلة.",
    }


def format_seed_hint(seed: bytes) -> str:
    return bytes_to_hex(seed)
