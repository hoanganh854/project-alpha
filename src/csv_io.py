"""CSV input/output helpers for OS_MEM_12 segmentation tables, requests, and traces."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Iterable

from .segmentation_core import (
    PrivilegeLevel,
    SegmentEntry,
    SegmentTable,
    SegmentTableError,
    TranslationResult,
    parse_int_flexible,
)

SEGMENT_CSV_HEADERS = [
    "segment_id",
    "name",
    "base",
    "limit",
    "permissions",
    "valid",
    "privilege",
]

REQUEST_CSV_HEADERS = [
    "request_id",
    "segment_id",
    "offset",
    "access_mode",
    "caller_mode",
    "note",
]

TRACE_CSV_HEADERS = [
    "request_id",
    "segment_id",
    "offset",
    "access_mode",
    "caller_mode",
    "status",
    "fault_code",
    "segment_name",
    "base",
    "limit",
    "permissions",
    "physical_address",
    "physical_address_hex",
    "message",
]


def _parse_bool(raw: str, field_name: str) -> bool:
    token = str(raw).strip().lower()
    if token in ("1", "true", "yes", "y", "valid"):
        return True
    if token in ("0", "false", "no", "n", "invalid"):
        return False
    raise ValueError(f"{field_name} phải là 1/0 hoặc true/false, nhận được: {raw!r}")


def parse_segments_csv_text(
    text: str,
    physical_memory_size: int = 8192,
    strict: bool = False,
) -> SegmentTable:
    """Parse a segment table CSV string into a SegmentTable object."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise SegmentTableError("File CSV bảng segment bị rỗng hoặc thiếu tiêu đề cột.")

    normalized_fields = {f.strip().lower() for f in reader.fieldnames if f}
    required = {"segment_id", "base", "limit"}
    missing = required - normalized_fields
    if missing:
        raise SegmentTableError(
            f"CSV bảng segment thiếu cột bắt buộc: {sorted(missing)}"
        )

    entries: list[SegmentEntry] = []
    for row_num, raw_row in enumerate(reader, start=2):
        # Skip completely empty rows
        if not any(v and str(v).strip() for v in raw_row.values()):
            continue
        row = {k.strip().lower(): (v.strip() if isinstance(v, str) else "") for k, v in raw_row.items() if k}
        try:
            seg_id = parse_int_flexible(row.get("segment_id", ""), "segment_id")
            name = row.get("name") or f"SEG_{seg_id}"
            base = parse_int_flexible(row.get("base", ""), "base")
            limit = parse_int_flexible(row.get("limit", ""), "limit")
            permissions = row.get("permissions") or "RW-"
            valid_raw = row.get("valid", "1")
            valid = _parse_bool(valid_raw if valid_raw != "" else "1", "valid")
            priv_raw = row.get("privilege", "USER")
            privilege = PrivilegeLevel.parse(priv_raw)
            entries.append(
                SegmentEntry(
                    segment_id=seg_id,
                    name=name,
                    base=base,
                    limit=limit,
                    permissions=permissions,
                    valid=valid,
                    privilege=privilege,
                )
            )
        except ValueError as exc:
            raise SegmentTableError(f"Lỗi tại dòng {row_num} của CSV segment: {exc}") from exc

    if not entries:
        raise SegmentTableError("CSV bảng segment không có dòng dữ liệu nào.")

    return SegmentTable(
        entries=entries,
        physical_memory_size=physical_memory_size,
        strict=strict,
    )


def load_segments_csv(
    path: str | Path,
    physical_memory_size: int = 8192,
    strict: bool = False,
) -> SegmentTable:
    """Read a segment table CSV file from disk."""
    content = Path(path).read_text(encoding="utf-8")
    return parse_segments_csv_text(
        content,
        physical_memory_size=physical_memory_size,
        strict=strict,
    )


def parse_requests_csv_text(text: str) -> list[dict[str, str]]:
    """Parse a logical-address request CSV string into raw dicts.

    Keeps segment_id and offset as raw strings so that invalid format tests
    (e.g., 'abc', '-5', '12.5') flow through translate_address and are recorded
    cleanly as INVALID_ADDRESS_FORMAT faults instead of crashing the batch run.
    """
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValueError("File CSV truy vấn bị rỗng hoặc thiếu tiêu đề cột.")

    normalized_fields = {f.strip().lower() for f in reader.fieldnames if f}
    required = {"segment_id", "offset"}
    missing = required - normalized_fields
    if missing:
        raise ValueError(f"CSV truy vấn thiếu cột bắt buộc: {sorted(missing)}")

    rows: list[dict[str, str]] = []
    idx = 0
    for raw_row in reader:
        if not any(v and str(v).strip() for v in raw_row.values()):
            continue
        idx += 1
        row = {k.strip().lower(): (v.strip() if isinstance(v, str) else "") for k, v in raw_row.items() if k}
        rows.append(
            {
                "request_id": row.get("request_id") or f"REQ-{idx:03d}",
                "segment_id": row.get("segment_id", ""),
                "offset": row.get("offset", ""),
                "access_mode": row.get("access_mode") or "R",
                "caller_mode": row.get("caller_mode") or "USER",
                "note": row.get("note", ""),
            }
        )
    return rows


def load_requests_csv(path: str | Path) -> list[dict[str, str]]:
    """Read logical-address requests from a CSV file on disk."""
    content = Path(path).read_text(encoding="utf-8")
    return parse_requests_csv_text(content)


def format_results_csv(results: Iterable[TranslationResult]) -> str:
    """Serialize translation results to RFC 4180 CSV text."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=TRACE_CSV_HEADERS)
    writer.writeheader()
    for res in results:
        writer.writerow(
            {
                "request_id": res.request_id,
                "segment_id": "" if res.segment_id is None else res.segment_id,
                "offset": "" if res.offset is None else res.offset,
                "access_mode": res.access_mode,
                "caller_mode": res.caller_mode,
                "status": res.status,
                "fault_code": res.fault_code.value,
                "segment_name": res.segment_name or "",
                "base": "" if res.base is None else res.base,
                "limit": "" if res.limit is None else res.limit,
                "permissions": res.permissions or "",
                "physical_address": "" if res.physical_address is None else res.physical_address,
                "physical_address_hex": (
                    f"0x{res.physical_address:X}" if res.physical_address is not None else ""
                ),
                "message": res.message,
            }
        )
    return buf.getvalue()


def save_results_csv(results: Iterable[TranslationResult], path: str | Path) -> Path:
    """Write translation results CSV to disk, creating parent directories if needed."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(format_results_csv(results), encoding="utf-8")
    return out_path
