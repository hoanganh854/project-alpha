"""Pure algorithmic core for OS_MEM_12: Segmentation and Logical Address Translation.

This module has zero GUI, HTTP, or filesystem dependencies so that the
translation logic, protection checks, overlap detection, and fragmentation
analysis can be verified independently against textbook/hand-calculated oracles.

References:
- Silberschatz, Galvin, Gagne — Operating System Concepts (10th ed.), Ch. 9.2 (Segmentation)
- Arpaci-Dusseau & Arpaci-Dusseau — OSTEP, Ch. 16 (Segmentation)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable, Literal


class AccessMode(str, Enum):
    """Memory access operation requested by the CPU."""

    READ = "R"
    WRITE = "W"
    EXEC = "X"

    @classmethod
    def parse(cls, raw: str) -> "AccessMode":
        """Normalize access mode string ('R', 'READ', 'W', 'WRITE', 'X', 'EXEC')."""
        token = str(raw).strip().upper()
        mapping = {
            "R": cls.READ,
            "READ": cls.READ,
            "W": cls.WRITE,
            "WRITE": cls.WRITE,
            "X": cls.EXEC,
            "EXEC": cls.EXEC,
            "EXECUTE": cls.EXEC,
        }
        if token not in mapping:
            raise ValueError(
                f"Chế độ truy cập không hợp lệ: {raw!r}. "
                "Chỉ chấp nhận R/READ, W/WRITE, hoặc X/EXEC."
            )
        return mapping[token]

    @property
    def label(self) -> str:
        labels = {
            AccessMode.READ: "READ (Đọc)",
            AccessMode.WRITE: "WRITE (Ghi)",
            AccessMode.EXEC: "EXEC (Thực thi)",
        }
        return labels[self]


class PrivilegeLevel(str, Enum):
    """Simplified CPU privilege ring (USER=Ring 3, KERNEL=Ring 0)."""

    USER = "USER"
    KERNEL = "KERNEL"

    @classmethod
    def parse(cls, raw: str) -> "PrivilegeLevel":
        token = str(raw).strip().upper()
        if token in ("", "USER", "U", "3", "RING3"):
            return cls.USER
        if token in ("KERNEL", "K", "SUPERVISOR", "SYS", "0", "RING0"):
            return cls.KERNEL
        raise ValueError(
            f"Mức đặc quyền không hợp lệ: {raw!r}. Chỉ chấp nhận USER hoặc KERNEL."
        )


class FaultCode(str, Enum):
    """Deterministic outcome codes for segment translation."""

    OK = "OK"
    INVALID_ADDRESS_FORMAT = "INVALID_ADDRESS_FORMAT"
    SEGMENT_NOT_FOUND = "SEGMENT_NOT_FOUND"
    SEGMENT_INVALID = "SEGMENT_INVALID"
    PRIVILEGE_VIOLATION = "PRIVILEGE_VIOLATION"
    SEGMENT_FAULT_BOUNDS = "SEGMENT_FAULT_BOUNDS"
    PROTECTION_FAULT = "PROTECTION_FAULT"
    PHYSICAL_OUT_OF_BOUNDS = "PHYSICAL_OUT_OF_BOUNDS"


LookupStrategy = Literal["dict", "linear"]


class SegmentTableError(ValueError):
    """Raised when constructing or validating a SegmentTable fails."""


def parse_int_flexible(raw: Any, field_name: str = "value") -> int:
    """Parse an integer given in decimal (e.g. '1400') or hex (e.g. '0x578').

    Rejects booleans, floats, empty strings, and malformed text explicitly.
    """
    if isinstance(raw, bool):
        raise ValueError(f"{field_name} không được là kiểu boolean: {raw!r}")
    if isinstance(raw, int):
        return raw
    text = str(raw).strip()
    if not text:
        raise ValueError(f"{field_name} không được để trống.")
    if "." in text:
        raise ValueError(f"{field_name} phải là số nguyên, nhận được: {raw!r}")
    try:
        return int(text, 0)
    except ValueError as exc:
        raise ValueError(
            f"{field_name} không phải số nguyên hợp lệ (thập phân hoặc hex 0x...): {raw!r}"
        ) from exc


def normalize_permissions(raw: str) -> str:
    """Normalize permission strings such as 'rw', 'R-X', 'rwx', '---' to 'RWX' mask form."""
    if raw is None:
        return "RW-"
    cleaned = str(raw).strip().upper().replace(" ", "")
    if cleaned in ("", "NONE", "---"):
        return "---"
    allowed_chars = set("RWX-")
    if not set(cleaned).issubset(allowed_chars):
        raise ValueError(
            f"Quyền truy cập không hợp lệ: {raw!r}. Chỉ dùng ký tự R, W, X, -."
        )
    has_r = "R" in cleaned
    has_w = "W" in cleaned
    has_x = "X" in cleaned
    return f"{'R' if has_r else '-'}{'W' if has_w else '-'}{'X' if has_x else '-'}"


@dataclass(frozen=True)
class SegmentEntry:
    """One row (descriptor) in the Segment Table."""

    segment_id: int
    name: str
    base: int
    limit: int
    permissions: str = "RW-"
    valid: bool = True
    privilege: PrivilegeLevel = PrivilegeLevel.USER

    def __post_init__(self) -> None:
        if isinstance(self.segment_id, bool) or not isinstance(self.segment_id, int):
            raise SegmentTableError(
                f"segment_id phải là số nguyên: {self.segment_id!r}"
            )
        if self.segment_id < 0:
            raise SegmentTableError(
                f"segment_id phải >= 0, nhận được {self.segment_id}"
            )
        if isinstance(self.base, bool) or not isinstance(self.base, int) or self.base < 0:
            raise SegmentTableError(
                f"Segment {self.segment_id}: base phải là số nguyên >= 0, nhận được {self.base!r}"
            )
        if isinstance(self.limit, bool) or not isinstance(self.limit, int) or self.limit < 0:
            raise SegmentTableError(
                f"Segment {self.segment_id}: limit phải là số nguyên >= 0, nhận được {self.limit!r}"
            )
        norm_name = str(self.name).strip() or f"SEG_{self.segment_id}"
        norm_perm = normalize_permissions(self.permissions)
        norm_priv = (
            self.privilege
            if isinstance(self.privilege, PrivilegeLevel)
            else PrivilegeLevel.parse(str(self.privilege))
        )
        object.__setattr__(self, "name", norm_name)
        object.__setattr__(self, "permissions", norm_perm)
        object.__setattr__(self, "privilege", norm_priv)

    @property
    def end(self) -> int:
        """Exclusive physical end address (base + limit)."""
        return self.base + self.limit

    @property
    def last_valid_physical(self) -> int | None:
        """Inclusive last valid physical byte address, or None if limit == 0."""
        if self.limit == 0:
            return None
        return self.base + self.limit - 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "segment_id": self.segment_id,
            "name": self.name,
            "base": self.base,
            "limit": self.limit,
            "end": self.end,
            "permissions": self.permissions,
            "valid": self.valid,
            "privilege": self.privilege.value,
        }


@dataclass(frozen=True)
class MemoryOverlap:
    """Represents a physical address range overlapped by two valid segments."""

    segment_a: int
    name_a: str
    segment_b: int
    name_b: str
    overlap_start: int
    overlap_end: int

    @property
    def overlap_size(self) -> int:
        return self.overlap_end - self.overlap_start

    def to_dict(self) -> dict[str, Any]:
        return {
            "segment_a": self.segment_a,
            "name_a": self.name_a,
            "segment_b": self.segment_b,
            "name_b": self.name_b,
            "overlap_start": self.overlap_start,
            "overlap_end": self.overlap_end,
            "overlap_size": self.overlap_size,
        }


@dataclass(frozen=True)
class MemoryInterval:
    """Interval inside physical memory (allocated segment, free hole, or overlap)."""

    start: int
    end: int
    kind: Literal["allocated", "free", "overlap"]
    segment_ids: tuple[int, ...] = ()
    label: str = ""

    @property
    def size(self) -> int:
        return self.end - self.start

    def to_dict(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "end": self.end,
            "size": self.size,
            "kind": self.kind,
            "segment_ids": list(self.segment_ids),
            "label": self.label,
        }


@dataclass(frozen=True)
class MemoryAnalysis:
    """Summary of physical memory layout, overlaps, and external fragmentation."""

    physical_memory_size: int
    total_allocated_bytes: int
    raw_sum_limits: int
    total_free_bytes: int
    largest_free_hole: int
    free_hole_count: int
    external_fragmentation_ratio: float
    utilization_ratio: float
    overlaps: tuple[MemoryOverlap, ...]
    out_of_ram_segments: tuple[int, ...]
    merged_intervals: tuple[MemoryInterval, ...]
    free_intervals: tuple[MemoryInterval, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "physical_memory_size": self.physical_memory_size,
            "total_allocated_bytes": self.total_allocated_bytes,
            "raw_sum_limits": self.raw_sum_limits,
            "total_free_bytes": self.total_free_bytes,
            "largest_free_hole": self.largest_free_hole,
            "free_hole_count": self.free_hole_count,
            "external_fragmentation_ratio": round(self.external_fragmentation_ratio, 6),
            "utilization_ratio": round(self.utilization_ratio, 6),
            "overlaps": [o.to_dict() for o in self.overlaps],
            "out_of_ram_segments": list(self.out_of_ram_segments),
            "merged_intervals": [m.to_dict() for m in self.merged_intervals],
            "free_intervals": [f.to_dict() for f in self.free_intervals],
        }


@dataclass(frozen=True)
class TraceStep:
    """One deterministic hardware-pipeline check during address translation."""

    step: int
    stage: str
    passed: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "stage": self.stage,
            "passed": self.passed,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class TranslationRequest:
    """A single logical-address memory reference."""

    segment_id: int
    offset: int
    access_mode: AccessMode = AccessMode.READ
    caller_mode: PrivilegeLevel = PrivilegeLevel.USER
    request_id: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "segment_id": self.segment_id,
            "offset": self.offset,
            "access_mode": self.access_mode.value,
            "caller_mode": self.caller_mode.value,
            "note": self.note,
        }


@dataclass(frozen=True)
class TranslationResult:
    """Output of translating one logical address through the Segment Table."""

    request_id: str
    segment_id: int | None
    offset: int | None
    access_mode: str
    caller_mode: str
    status: str  # "OK" or "FAULT"
    fault_code: FaultCode
    physical_address: int | None
    candidate_address: int | None  # Diagnostic only (never returned as valid PA on fault)
    segment_name: str | None
    base: int | None
    limit: int | None
    permissions: str | None
    message: str
    trace: tuple[TraceStep, ...] = field(default_factory=tuple)

    @property
    def ok(self) -> bool:
        return self.fault_code == FaultCode.OK

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "segment_id": self.segment_id,
            "offset": self.offset,
            "access_mode": self.access_mode,
            "caller_mode": self.caller_mode,
            "status": self.status,
            "fault_code": self.fault_code.value,
            "physical_address": self.physical_address,
            "physical_address_hex": (
                f"0x{self.physical_address:X}"
                if self.physical_address is not None
                else None
            ),
            "candidate_address": self.candidate_address,
            "segment_name": self.segment_name,
            "base": self.base,
            "limit": self.limit,
            "permissions": self.permissions,
            "message": self.message,
            "trace": [t.to_dict() for t in self.trace],
        }


def detect_overlaps(entries: Iterable[SegmentEntry]) -> tuple[MemoryOverlap, ...]:
    """Detect all pairwise overlaps among valid non-empty segments in O(S log S + K).

    Zero-limit segments occupy no physical bytes and therefore cannot overlap.
    Deterministic tie-breaking: sorted by (base, segment_id).
    """
    active = sorted(
        (e for e in entries if e.valid and e.limit > 0),
        key=lambda e: (e.base, e.segment_id),
    )
    overlaps: list[MemoryOverlap] = []
    for i in range(len(active)):
        a = active[i]
        for j in range(i + 1, len(active)):
            b = active[j]
            if b.base >= a.end:
                # Because active is sorted by base ascending, no later segment overlaps a.
                break
            ov_start = max(a.base, b.base)
            ov_end = min(a.end, b.end)
            if ov_start < ov_end:
                first, second = (a, b) if a.segment_id <= b.segment_id else (b, a)
                overlaps.append(
                    MemoryOverlap(
                        segment_a=first.segment_id,
                        name_a=first.name,
                        segment_b=second.segment_id,
                        name_b=second.name,
                        overlap_start=ov_start,
                        overlap_end=ov_end,
                    )
                )
    overlaps.sort(key=lambda o: (o.overlap_start, o.segment_a, o.segment_b))
    return tuple(overlaps)


class SegmentTable:
    """In-memory Segment Table supporting O(1) dict and O(S) linear lookup strategies.

    Invariants (strict mode):
    - All segment_id values are unique and >= 0.
    - All valid segments satisfy base >= 0, limit >= 0, base + limit <= physical_memory_size.
    - No two valid non-empty segments overlap in physical memory.
    """

    def __init__(
        self,
        entries: Iterable[SegmentEntry],
        physical_memory_size: int = 8192,
        strict: bool = False,
    ) -> None:
        if (
            isinstance(physical_memory_size, bool)
            or not isinstance(physical_memory_size, int)
            or physical_memory_size <= 0
        ):
            raise SegmentTableError(
                f"physical_memory_size phải là số nguyên > 0, nhận được {physical_memory_size!r}"
            )

        self.physical_memory_size = physical_memory_size
        self.strict = strict
        self._entries_list: list[SegmentEntry] = []
        self._entries_dict: dict[int, SegmentEntry] = {}

        for entry in entries:
            if entry.segment_id in self._entries_dict:
                raise SegmentTableError(
                    f"Trùng lặp segment_id = {entry.segment_id} trong bảng segment."
                )
            self._entries_dict[entry.segment_id] = entry
            self._entries_list.append(entry)

        # Canonical deterministic ordering by segment_id (STLR order)
        self._entries_list.sort(key=lambda e: e.segment_id)

        self.overlaps = detect_overlaps(self._entries_list)
        self.out_of_ram_segments = tuple(
            e.segment_id
            for e in self._entries_list
            if e.valid and e.end > self.physical_memory_size
        )

        if self.strict:
            if self.out_of_ram_segments:
                raise SegmentTableError(
                    f"Segment vượt quá dung lượng RAM ({self.physical_memory_size} bytes): "
                    f"{list(self.out_of_ram_segments)}"
                )
            if self.overlaps:
                first = self.overlaps[0]
                raise SegmentTableError(
                    f"Phát hiện chồng lấn vùng nhớ giữa Segment {first.segment_a} ({first.name_a}) "
                    f"và Segment {first.segment_b} ({first.name_b}) tại "
                    f"[{first.overlap_start}, {first.overlap_end})."
                )

    @property
    def entries(self) -> tuple[SegmentEntry, ...]:
        return tuple(self._entries_list)

    @property
    def stlr(self) -> int:
        """Segment Table Length Register (number of descriptors in the table)."""
        return len(self._entries_list)

    def lookup(
        self, segment_id: int, strategy: LookupStrategy = "dict"
    ) -> SegmentEntry | None:
        """Find a descriptor by segment_id using either O(1) dict or O(S) linear scan."""
        if strategy == "dict":
            return self._entries_dict.get(segment_id)
        if strategy == "linear":
            for entry in self._entries_list:
                if entry.segment_id == segment_id:
                    return entry
            return None
        raise ValueError(f"Chiến lược tra cứu không hợp lệ: {strategy!r}")

    def analyze(self) -> MemoryAnalysis:
        return analyze_memory_map(self)

    def to_dict(self) -> dict[str, Any]:
        return {
            "physical_memory_size": self.physical_memory_size,
            "strict": self.strict,
            "stlr": self.stlr,
            "entries": [e.to_dict() for e in self._entries_list],
            "analysis": self.analyze().to_dict(),
        }


def analyze_memory_map(table: SegmentTable) -> MemoryAnalysis:
    """Compute merged physical allocation intervals, free holes, and external fragmentation.

    External fragmentation ratio follows the standard OS definition:
        F_ext = 1 - (largest_free_hole / total_free_bytes)   if total_free_bytes > 0
                0.0                                           otherwise
    Segments exceeding physical_memory_size are clamped for interval partitioning
    while still reported explicitly in out_of_ram_segments.
    """
    ram_size = table.physical_memory_size
    active = [e for e in table.entries if e.valid and e.limit > 0]
    raw_sum_limits = sum(e.limit for e in active)

    clamped_ranges: list[tuple[int, int, int]] = []
    for e in active:
        start = max(0, min(e.base, ram_size))
        end = max(0, min(e.end, ram_size))
        if start < end:
            clamped_ranges.append((start, end, e.segment_id))
    clamped_ranges.sort(key=lambda item: (item[0], item[1], item[2]))

    merged: list[MemoryInterval] = []
    for start, end, seg_id in clamped_ranges:
        if not merged or start > merged[-1].end:
            merged.append(
                MemoryInterval(
                    start=start,
                    end=end,
                    kind="allocated",
                    segment_ids=(seg_id,),
                    label=f"S{seg_id}",
                )
            )
        else:
            prev = merged[-1]
            new_ids = prev.segment_ids if seg_id in prev.segment_ids else (*prev.segment_ids, seg_id)
            is_strict_overlap = start < prev.end or prev.kind == "overlap"
            kind: Literal["allocated", "free", "overlap"] = (
                "overlap" if is_strict_overlap else "allocated"
            )
            merged[-1] = MemoryInterval(
                start=prev.start,
                end=max(prev.end, end),
                kind=kind,
                segment_ids=new_ids,
                label="+".join(f"S{i}" for i in new_ids),
            )

    free_intervals: list[MemoryInterval] = []
    cursor = 0
    for iv in merged:
        if iv.start > cursor:
            free_intervals.append(
                MemoryInterval(
                    start=cursor,
                    end=iv.start,
                    kind="free",
                    segment_ids=(),
                    label="FREE",
                )
            )
        cursor = max(cursor, iv.end)
    if cursor < ram_size:
        free_intervals.append(
            MemoryInterval(
                start=cursor,
                end=ram_size,
                kind="free",
                segment_ids=(),
                label="FREE",
            )
        )

    total_allocated = sum(iv.size for iv in merged)
    total_free = sum(iv.size for iv in free_intervals)
    largest_hole = max((iv.size for iv in free_intervals), default=0)
    ext_frag = 1.0 - (largest_hole / total_free) if total_free > 0 else 0.0
    utilization = total_allocated / ram_size if ram_size > 0 else 0.0

    return MemoryAnalysis(
        physical_memory_size=ram_size,
        total_allocated_bytes=total_allocated,
        raw_sum_limits=raw_sum_limits,
        total_free_bytes=total_free,
        largest_free_hole=largest_hole,
        free_hole_count=len(free_intervals),
        external_fragmentation_ratio=ext_frag,
        utilization_ratio=utilization,
        overlaps=table.overlaps,
        out_of_ram_segments=table.out_of_ram_segments,
        merged_intervals=tuple(merged),
        free_intervals=tuple(free_intervals),
    )


def translate_address(
    table: SegmentTable,
    segment_id: Any,
    offset: Any,
    access_mode: str | AccessMode = AccessMode.READ,
    caller_mode: str | PrivilegeLevel = PrivilegeLevel.USER,
    request_id: str = "",
    strategy: LookupStrategy = "dict",
    include_trace: bool = True,
) -> TranslationResult:
    """Translate logical address <segment_id, offset> into a physical address.

    Deterministic check ordering (fail-closed — physical_address is always None on fault):
      1. Validate logical address & access/caller syntax/domain (no negative values)
      2. Segment Table lookup (STBR + s) -> SEGMENT_NOT_FOUND
      3. Valid / present bit check -> SEGMENT_INVALID
      4. Privilege ring check (USER cannot access KERNEL) -> PRIVILEGE_VIOLATION
      5. Bounds check (0 <= offset < limit) -> SEGMENT_FAULT_BOUNDS
      6. R/W/X protection check -> PROTECTION_FAULT
      7. Address addition: PA = base + offset
      8. Physical RAM upper-bound check (PA < physical_memory_size) -> PHYSICAL_OUT_OF_BOUNDS
    """
    trace: list[TraceStep] = []

    def add_step(num: int, stage: str, passed: bool, detail: str) -> None:
        if include_trace:
            trace.append(TraceStep(step=num, stage=stage, passed=passed, detail=detail))

    # Step 1: Parse & validate input domain
    try:
        parsed_access = (
            access_mode if isinstance(access_mode, AccessMode) else AccessMode.parse(access_mode)
        )
        access_str = parsed_access.value
    except ValueError as exc:
        add_step(1, "Validate Input", False, str(exc))
        return TranslationResult(
            request_id=request_id,
            segment_id=None,
            offset=None,
            access_mode=str(access_mode),
            caller_mode=str(caller_mode),
            status="FAULT",
            fault_code=FaultCode.INVALID_ADDRESS_FORMAT,
            physical_address=None,
            candidate_address=None,
            segment_name=None,
            base=None,
            limit=None,
            permissions=None,
            message=str(exc),
            trace=tuple(trace),
        )

    try:
        parsed_caller = (
            caller_mode
            if isinstance(caller_mode, PrivilegeLevel)
            else PrivilegeLevel.parse(caller_mode)
        )
        caller_str = parsed_caller.value
    except ValueError as exc:
        add_step(1, "Validate Input", False, str(exc))
        return TranslationResult(
            request_id=request_id,
            segment_id=None,
            offset=None,
            access_mode=access_str,
            caller_mode=str(caller_mode),
            status="FAULT",
            fault_code=FaultCode.INVALID_ADDRESS_FORMAT,
            physical_address=None,
            candidate_address=None,
            segment_name=None,
            base=None,
            limit=None,
            permissions=None,
            message=str(exc),
            trace=tuple(trace),
        )

    try:
        seg_id = parse_int_flexible(segment_id, "segment_id")
        off = parse_int_flexible(offset, "offset")
    except ValueError as exc:
        add_step(1, "Validate Input", False, str(exc))
        return TranslationResult(
            request_id=request_id,
            segment_id=None,
            offset=None,
            access_mode=access_str,
            caller_mode=caller_str,
            status="FAULT",
            fault_code=FaultCode.INVALID_ADDRESS_FORMAT,
            physical_address=None,
            candidate_address=None,
            segment_name=None,
            base=None,
            limit=None,
            permissions=None,
            message=str(exc),
            trace=tuple(trace),
        )

    if seg_id < 0:
        msg = f"segment_id âm ({seg_id}) không hợp lệ; phải >= 0."
        add_step(1, "Validate Input", False, msg)
        return TranslationResult(
            request_id=request_id,
            segment_id=seg_id,
            offset=off,
            access_mode=access_str,
            caller_mode=caller_str,
            status="FAULT",
            fault_code=FaultCode.INVALID_ADDRESS_FORMAT,
            physical_address=None,
            candidate_address=None,
            segment_name=None,
            base=None,
            limit=None,
            permissions=None,
            message=msg,
            trace=tuple(trace),
        )

    if off < 0:
        msg = f"offset âm ({off}) không hợp lệ; phải thỏa 0 <= offset < limit."
        add_step(1, "Validate Input", False, msg)
        return TranslationResult(
            request_id=request_id,
            segment_id=seg_id,
            offset=off,
            access_mode=access_str,
            caller_mode=caller_str,
            status="FAULT",
            fault_code=FaultCode.INVALID_ADDRESS_FORMAT,
            physical_address=None,
            candidate_address=None,
            segment_name=None,
            base=None,
            limit=None,
            permissions=None,
            message=msg,
            trace=tuple(trace),
        )

    add_step(
        1,
        "Validate Input",
        True,
        f"Địa chỉ logic <s={seg_id}, d={off}> hợp lệ; quyền yêu cầu={access_str}, chế độ={caller_str}.",
    )

    # Step 2: Segment table lookup
    entry = table.lookup(seg_id, strategy=strategy)
    if entry is None:
        msg = f"Segmentation Fault: Không tìm thấy Segment {seg_id} trong bảng segment (STLR={table.stlr})."
        add_step(2, "Segment Lookup", False, msg)
        return TranslationResult(
            request_id=request_id,
            segment_id=seg_id,
            offset=off,
            access_mode=access_str,
            caller_mode=caller_str,
            status="FAULT",
            fault_code=FaultCode.SEGMENT_NOT_FOUND,
            physical_address=None,
            candidate_address=None,
            segment_name=None,
            base=None,
            limit=None,
            permissions=None,
            message=msg,
            trace=tuple(trace),
        )

    add_step(
        2,
        "Segment Lookup",
        True,
        f"Tìm thấy Segment {seg_id} ({entry.name}): base={entry.base}, limit={entry.limit}, "
        f"perm={entry.permissions}, valid={int(entry.valid)}, ring={entry.privilege.value} [{strategy}].",
    )

    # Step 3: Valid bit check
    if not entry.valid:
        msg = f"Segmentation Fault: Segment {seg_id} ({entry.name}) đang ở trạng thái invalid (valid=0)."
        add_step(3, "Valid Bit Check", False, msg)
        return TranslationResult(
            request_id=request_id,
            segment_id=seg_id,
            offset=off,
            access_mode=access_str,
            caller_mode=caller_str,
            status="FAULT",
            fault_code=FaultCode.SEGMENT_INVALID,
            physical_address=None,
            candidate_address=None,
            segment_name=entry.name,
            base=entry.base,
            limit=entry.limit,
            permissions=entry.permissions,
            message=msg,
            trace=tuple(trace),
        )

    add_step(3, "Valid Bit Check", True, f"valid=1 (Segment {seg_id} đang hợp lệ trong bảng).")

    # Step 4: Privilege ring check
    if parsed_caller == PrivilegeLevel.USER and entry.privilege == PrivilegeLevel.KERNEL:
        msg = (
            f"Privilege Violation: Tiến trình USER không được phép truy cập "
            f"Segment {seg_id} ({entry.name}) có đặc quyền KERNEL."
        )
        add_step(4, "Privilege Check", False, msg)
        return TranslationResult(
            request_id=request_id,
            segment_id=seg_id,
            offset=off,
            access_mode=access_str,
            caller_mode=caller_str,
            status="FAULT",
            fault_code=FaultCode.PRIVILEGE_VIOLATION,
            physical_address=None,
            candidate_address=entry.base + off,
            segment_name=entry.name,
            base=entry.base,
            limit=entry.limit,
            permissions=entry.permissions,
            message=msg,
            trace=tuple(trace),
        )

    add_step(
        4,
        "Privilege Check",
        True,
        f"caller={caller_str} được phép truy cập segment ring={entry.privilege.value}.",
    )

    # Step 5: Bounds check (strict inequality: 0 <= offset < limit)
    if entry.limit == 0 or off >= entry.limit:
        if entry.limit == 0:
            reason = f"Segment {seg_id} ({entry.name}) có limit=0 (rỗng), mọi offset đều vượt biên."
        elif off == entry.limit:
            reason = (
                f"Lỗi biên off-by-one: offset={off} == limit={entry.limit} "
                f"(vùng hợp lệ là 0..{entry.limit - 1})."
            )
        else:
            reason = (
                f"offset={off} >= limit={entry.limit} "
                f"(vượt quá {off - entry.limit + 1} byte ngoài vùng hợp lệ 0..{entry.limit - 1})."
            )
        msg = f"Segmentation Fault (Bounds): {reason}"
        add_step(5, "Bounds Check", False, msg)
        return TranslationResult(
            request_id=request_id,
            segment_id=seg_id,
            offset=off,
            access_mode=access_str,
            caller_mode=caller_str,
            status="FAULT",
            fault_code=FaultCode.SEGMENT_FAULT_BOUNDS,
            physical_address=None,
            candidate_address=entry.base + off,
            segment_name=entry.name,
            base=entry.base,
            limit=entry.limit,
            permissions=entry.permissions,
            message=msg,
            trace=tuple(trace),
        )

    add_step(
        5,
        "Bounds Check",
        True,
        f"0 <= {off} < {entry.limit} (đạt điều kiện giới hạn).",
    )

    # Step 6: Memory protection check (R/W/X)
    if access_str not in entry.permissions:
        msg = (
            f"Protection Fault: Segment {seg_id} ({entry.name}) có quyền {entry.permissions}, "
            f"không cho phép thao tác {parsed_access.label}."
        )
        add_step(6, "Permission Check", False, msg)
        return TranslationResult(
            request_id=request_id,
            segment_id=seg_id,
            offset=off,
            access_mode=access_str,
            caller_mode=caller_str,
            status="FAULT",
            fault_code=FaultCode.PROTECTION_FAULT,
            physical_address=None,
            candidate_address=entry.base + off,
            segment_name=entry.name,
            base=entry.base,
            limit=entry.limit,
            permissions=entry.permissions,
            message=msg,
            trace=tuple(trace),
        )

    add_step(
        6,
        "Permission Check",
        True,
        f"Thao tác {access_str} được phép trong mặt nạ quyền {entry.permissions}.",
    )

    # Step 7: Address addition
    physical_address = entry.base + off
    add_step(
        7,
        "Physical Address Adder",
        True,
        f"PA = base + offset = {entry.base} + {off} = {physical_address} (0x{physical_address:X}).",
    )

    # Step 8: Physical RAM upper-bound check
    if physical_address >= table.physical_memory_size:
        msg = (
            f"Physical Memory Fault: Địa chỉ vật lý {physical_address} >= RAM size "
            f"{table.physical_memory_size} bytes."
        )
        add_step(8, "Physical RAM Bound", False, msg)
        return TranslationResult(
            request_id=request_id,
            segment_id=seg_id,
            offset=off,
            access_mode=access_str,
            caller_mode=caller_str,
            status="FAULT",
            fault_code=FaultCode.PHYSICAL_OUT_OF_BOUNDS,
            physical_address=None,
            candidate_address=physical_address,
            segment_name=entry.name,
            base=entry.base,
            limit=entry.limit,
            permissions=entry.permissions,
            message=msg,
            trace=tuple(trace),
        )

    add_step(
        8,
        "Physical RAM Bound",
        True,
        f"0 <= {physical_address} < {table.physical_memory_size} bytes (hợp lệ trong RAM vật lý).",
    )

    return TranslationResult(
        request_id=request_id,
        segment_id=seg_id,
        offset=off,
        access_mode=access_str,
        caller_mode=caller_str,
        status="OK",
        fault_code=FaultCode.OK,
        physical_address=physical_address,
        candidate_address=physical_address,
        segment_name=entry.name,
        base=entry.base,
        limit=entry.limit,
        permissions=entry.permissions,
        message=(
            f"Dịch thành công: <{seg_id}, {off}> ({access_str}) -> "
            f"PA={physical_address} (0x{physical_address:X}) trong {entry.name}."
        ),
        trace=tuple(trace),
    )


def translate_batch(
    table: SegmentTable,
    requests: Iterable[dict[str, Any] | TranslationRequest],
    strategy: LookupStrategy = "dict",
    include_trace: bool = True,
) -> list[TranslationResult]:
    """Translate a sequence of logical address requests deterministically."""
    results: list[TranslationResult] = []
    for idx, req in enumerate(requests, start=1):
        if isinstance(req, TranslationRequest):
            req_id = req.request_id or f"REQ-{idx:03d}"
            results.append(
                translate_address(
                    table=table,
                    segment_id=req.segment_id,
                    offset=req.offset,
                    access_mode=req.access_mode,
                    caller_mode=req.caller_mode,
                    request_id=req_id,
                    strategy=strategy,
                    include_trace=include_trace,
                )
            )
        else:
            req_id = str(req.get("request_id") or f"REQ-{idx:03d}")
            results.append(
                translate_address(
                    table=table,
                    segment_id=req.get("segment_id"),
                    offset=req.get("offset"),
                    access_mode=req.get("access_mode", "R"),
                    caller_mode=req.get("caller_mode", "USER"),
                    request_id=req_id,
                    strategy=strategy,
                    include_trace=include_trace,
                )
            )
    return results
