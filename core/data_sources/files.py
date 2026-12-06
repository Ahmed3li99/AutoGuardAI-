"""Recorded file sources: CSV, Excel and JSON."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from copy import deepcopy
from pathlib import Path

import pandas as pd

from core.data_sources.base import DataSourceError, SourceCapabilities, VehicleDataSource
from core.mapping import ColumnMapping, auto_mapping, clean_column_name, detect_mapping
from core.preprocessing.normalize import normalize
from core.schema import DataOrigin, NormalizedSession, TimeBasis
from core.validation.quality import QualityReport

MAX_FILE_BYTES = 500 * 1024 * 1024

# REV-010: a recording written by tools/obd_mcp is a CSV plus a JSON sidecar of the same name that holds
# the code scan, the MIL, their time and the origin. The note prefix lets the code-scan text explain a
# sidecar that is missing or does not match, instead of a bare "no scan saved".
OBD_LINK_NOTE = "OBD_RECORDING_LINK:"
OBD_RECORDER = "tools/obd_mcp"
_OBD_RECORDING_NAME = re.compile(r"^obd-\d{8}-\d{6}")
_LINKED_ORIGINS = {DataOrigin.SYNTHETIC.value: DataOrigin.SYNTHETIC, DataOrigin.LIVE_OBD.value: DataOrigin.LIVE_OBD}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _clean_frame(df: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns=clean_column_name)
    # Drop fully empty 'Unnamed: N' columns produced by trailing delimiters.
    drop = [c for c in df.columns if str(c).startswith("Unnamed") and df[c].isna().all()]
    return df.drop(columns=drop)


def read_csv_robust(path: Path) -> pd.DataFrame:
    with open(path, "rb") as f:
        head = f.read(65536)
    text = head.decode("utf-8-sig", errors="replace")
    try:
        delim = csv.Sniffer().sniff(text.split("\n", 1)[0] + "\n", delimiters=",;\t|").delimiter
    except csv.Error:
        delim = ","
    decimal = ","
    if delim == ",":
        decimal = "."
    else:
        # ';' separated files may still use '.' decimals - check the data lines.
        body = "\n".join(text.splitlines()[1:20])
        if body.count(".") > body.count(","):
            decimal = "."
    # index_col=False: carOBD rows end with a trailing delimiter; without this
    # pandas silently shifts every column by one (verified on drive1.csv).
    return pd.read_csv(path, sep=delim, decimal=decimal, skipinitialspace=True,
                       index_col=False, encoding="utf-8-sig", low_memory=False)


def read_table(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise DataSourceError(f"File not found: {path}")
    if path.stat().st_size == 0:
        raise DataSourceError(f"File is empty: {path.name}")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise DataSourceError(f"File is larger than {MAX_FILE_BYTES >> 20} MB: {path.name}")
    ext = path.suffix.lower()
    try:
        if ext in (".csv", ".txt", ".tsv"):
            df = read_csv_robust(path)
        elif ext in (".xlsx", ".xlsm", ".xls"):
            df = pd.read_excel(path, sheet_name=0)
        elif ext == ".json":
            obj = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(obj, dict) and "data" in obj and "columns" in obj:
                df = pd.DataFrame(obj["data"], columns=obj["columns"])
            elif isinstance(obj, dict) and "readings" in obj:
                df = pd.json_normalize(obj["readings"])
            elif isinstance(obj, list):
                df = pd.json_normalize(obj)
            else:
                raise DataSourceError("Unsupported JSON layout: expected a list of records, "
                                      "{'readings': [...]} or {'columns': [...], 'data': [...]}.")
        else:
            raise DataSourceError(f"Unsupported file type '{ext}'. Use CSV, XLSX or JSON.")
    except DataSourceError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise DataSourceError(f"{path.name} is not valid text/JSON: {e}") from e
    except Exception as e:  # pandas/openpyxl raise many types on corrupt input
        raise DataSourceError(f"Could not parse {path.name}: {type(e).__name__}: {e}") from e
    df = _clean_frame(df)
    if df.empty or df.shape[1] == 0:
        raise DataSourceError(f"{path.name} contains no data rows.")
    return df


def read_preview(path: str | Path, n: int = 200) -> pd.DataFrame:
    return read_table(path).head(n)


def _not_linked(session: NormalizedSession, reason: str, detail: str) -> None:
    session.meta.notes.append(f"{OBD_LINK_NOTE} not linked ({reason}): {detail} "
                              "The code scan and MIL of this recording are not shown.")


_SCAN_STATUSES = {"ok", "failed", "unsupported", "not_run"}
SCAN_DAMAGED = "damaged"     # a part of a linked scan whose saved fields are missing or of the wrong type


def _checked_part(part) -> tuple[dict, bool]:
    """(part, damaged) for one stored or pending scan entry of a sidecar.

    A completed request ("ok") is evidence only with a list of code strings: an empty list says no code was
    returned, a missing or malformed list says nothing, so it becomes "damaged" instead of an empty result.
    A request that did not complete carries no codes; codes saved next to it are contradictory and dropped.
    """
    status = part.get("status") if isinstance(part, dict) else None
    if not isinstance(status, str) or status not in _SCAN_STATUSES:     # a list or dict status is damage too
        return {**(part if isinstance(part, dict) else {}), "status": SCAN_DAMAGED, "codes": []}, True
    codes = part.get("codes")
    if status == "ok":
        if isinstance(codes, list) and all(isinstance(c, str) and c.strip() for c in codes):
            return part, False
        return {**part, "status": SCAN_DAMAGED, "codes": []}, True
    return {**part, "codes": []}, codes not in (None, [])


def _checked_scan(scan: dict) -> tuple[dict, list[str]]:
    """The sidecar's scan with each damaged field marked, and the names of those fields (REV-010).

    A well-formed scan is returned unchanged. Valid evidence is kept next to a damaged part: a readable
    MIL stays when the code list is broken, and the reverse.
    """
    out, damaged = dict(scan), []
    stored, bad = _checked_part({"status": scan.get("status"), "codes": scan.get("codes")})
    if bad:
        damaged.append("codes")
    out["status"], out["codes"] = stored["status"], stored["codes"]
    pending, bad = _checked_part(scan.get("pending"))    # the recorder always writes it, so absent is damage
    if bad:
        damaged.append("pending")
    out["pending"] = pending
    if not (scan.get("mil") is None or isinstance(scan.get("mil"), bool)):   # 1 or "on" is not a MIL reading
        out["mil"], out["mil_status"] = None, SCAN_DAMAGED      # unknown because damaged, not because unread
        damaged.append("mil")
    details = scan.get("details")
    details = details if isinstance(details, list) else [] if details is None else None
    kept = [d for d in details or [] if isinstance(d, dict) and isinstance(d.get("code"), str)]
    if details is None or len(kept) != len(details):
        damaged.append("details")
    out["details"] = kept
    for key in ("scanned_at", "source"):
        if scan.get(key) is not None and not isinstance(scan.get(key), str):
            out[key] = None
            damaged.append(key)
    return (deepcopy(out), damaged) if damaged else (deepcopy(scan), [])


def link_obd_recording(path: Path, session: NormalizedSession) -> None:
    """Attach the sidecar evidence of a tools/obd_mcp recording to the session opened from its CSV.

    The sidecar is used only when it names this recorder and its CSV sha256 equals the opened file's,
    so a renamed, edited or foreign CSV never borrows another recording's scan. A sidecar that is missing,
    unreadable, older than the identity check or for other data leaves the scan unknown with a note.
    A JSON next to a CSV that was not written by the recorder is ignored.
    """
    if path.suffix.lower() != ".csv":
        return
    sidecar = path.with_suffix(".json")
    looks_recorded = bool(_OBD_RECORDING_NAME.match(path.name))
    if not sidecar.is_file():
        if looks_recorded:
            _not_linked(session, "missing", f"{sidecar.name} was not found next to the CSV.")
            if session.meta.origin == DataOrigin.SYNTHETIC:     # the simulator's clock, not a recorded time
                session.meta.time_basis, session.meta.start_timestamp = TimeBasis.SYNTHETIC_CLOCK, None
        return
    try:
        meta = json.loads(sidecar.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        if looks_recorded:
            _not_linked(session, "unreadable", f"{sidecar.name} could not be read ({type(e).__name__}).")
        return
    if not isinstance(meta, dict) or meta.get("recorded_by") != OBD_RECORDER:
        return
    rec = meta.get("recording") if isinstance(meta.get("recording"), dict) else {}
    expected = rec.get("csv_sha256")
    if not expected:
        _not_linked(session, "no_identity", f"{sidecar.name} was written before recordings carried the CSV "
                                             "fingerprint, so it cannot be matched to this file.")
        return
    if expected != session.meta.source_sha256:
        _not_linked(session, "mismatch", f"{sidecar.name} describes different data (CSV sha256 differs).")
        return
    scan = meta.get("diagnostic_scan")
    if not isinstance(scan, dict):    # the recorder always scans first, so this is a damaged file
        session.meta.notes.append(f"{OBD_LINK_NOTE} scan not restored (scan_damaged): {sidecar.name} matches this "
                                  f"CSV but has no readable code scan (diagnostic_scan is {type(scan).__name__}). "
                                  "The code scan and MIL are unknown; origin and counters are still linked.")
        damaged = None
    else:
        scan, damaged = _checked_scan(scan)
    session.meta.diagnostic_scan = scan if damaged is not None else None
    if damaged:
        session.meta.notes.append(f"{OBD_LINK_NOTE} damaged scan fields in {sidecar.name}: "
                                  f"{', '.join(damaged)}. Those parts are shown as damaged, not as empty.")
    counters = meta.get("vehicle_counters")
    if isinstance(counters, dict):
        session.meta.vehicle_counters = deepcopy(counters)
    origin = _LINKED_ORIGINS.get(str(meta.get("origin")))
    if origin is not None and session.meta.origin != DataOrigin.SYNTHETIC:   # never upgrade synthetic data
        session.meta.origin = origin
    # The CSV's t_s is the recorder's elapsed time; the sidecar says what clock it is and when the trip began.
    try:
        basis = TimeBasis(meta.get("time_basis"))
    except ValueError:
        basis = None
    if session.meta.origin == DataOrigin.SYNTHETIC:
        basis = TimeBasis.SYNTHETIC_CLOCK
    if basis is not None:
        start = meta.get("start_timestamp") if basis == TimeBasis.ABSOLUTE else None
        if basis == TimeBasis.ABSOLUTE and not isinstance(start, str):
            basis = session.meta.time_basis                     # no start time: keep the file's own basis
        session.meta.time_basis, session.meta.start_timestamp = basis, start
    for note in meta.get("notes") or []:
        if isinstance(note, str) and note not in session.meta.notes:
            session.meta.notes.append(note)
    restored = "code scan, MIL, scan time" if session.meta.diagnostic_scan else "no readable code scan;"
    session.meta.notes.append(f"{OBD_LINK_NOTE} linked to {sidecar.name} (CSV sha256 verified): "
                              f"{restored} origin {session.meta.origin.value}.")


def obd_link_problem(notes: list[str]) -> str | None:
    """Reason code of a sidecar whose scan was not restored ('missing', 'unreadable', 'no_identity', 'mismatch',
    or 'scan_damaged' when the sidecar matched but holds no readable scan)."""
    for note in notes:
        m = re.match(re.escape(OBD_LINK_NOTE) + r" (?:not linked|scan not restored) \((\w+)\)", note)
        if m:
            return m.group(1)
    return None


class RecordedFileSource(VehicleDataSource):
    """CSV/XLSX/JSON reader. The concrete format is chosen by file extension;
    CSVDataSource / ExcelDataSource / JSONDataSource are aliases kept for
    readability where a specific type is expected."""

    def __init__(self, path: str | Path, mapping: ColumnMapping | None = None,
                 playback_interval_s: float | None = None):
        self.path = Path(path)
        self.name = self.path.name
        self._mapping = mapping
        self._interval = playback_interval_s
        self._raw: pd.DataFrame | None = None
        self._sha256: str | None = None
        self._session: NormalizedSession | None = None
        self.quality: QualityReport | None = None

    @property
    def raw(self) -> pd.DataFrame:
        if self._raw is None:
            # Fingerprint the file when it is parsed, not later: the hash decides whether a recording's
            # sidecar evidence is linked (REV-010), so it must describe the bytes that were analysed.
            before = sha256_file(self.path) if self.path.is_file() else None
            self._raw = read_table(self.path)
            after = sha256_file(self.path)
            if before != after:
                self._raw = None
                raise DataSourceError(f"{self.name} changed while it was being read; open it again.")
            self._sha256 = after
        return self._raw

    @property
    def mapping(self) -> ColumnMapping:
        if self._mapping is None:
            cols = list(self.raw.columns)
            self._mapping = detect_mapping(cols) or auto_mapping(cols)
        return self._mapping

    def set_mapping(self, mapping: ColumnMapping) -> None:
        self._mapping = mapping
        self._session = None

    def read_session(self) -> NormalizedSession:
        if self._session is None:
            try:
                self._session, self.quality = normalize(
                    self.raw, self.mapping, self.name, DataOrigin.RECORDED,
                    source_sha256=self._sha256, playback_interval_s=self._interval)
            except ValueError as e:
                raise DataSourceError(f"{self.name}: {e}") from e
            link_obd_recording(self.path, self._session)
        return self._session

    def capabilities(self) -> SourceCapabilities:
        s = self.read_session()
        return SourceCapabilities(s.meta.origin, s.meta.time_basis, tuple(s.signals))


CSVDataSource = ExcelDataSource = JSONDataSource = RecordedFileSource


def session_from_dataframe(df: pd.DataFrame, name: str, mapping: ColumnMapping | None = None,
                           origin: DataOrigin = DataOrigin.RECORDED
                           ) -> tuple[NormalizedSession, QualityReport]:
    df = _clean_frame(df)
    mapping = mapping or detect_mapping(list(df.columns)) or auto_mapping(list(df.columns))
    return normalize(df, mapping, name, origin)


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")
