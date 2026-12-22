"""Reproducible stress & performance benchmark for OS_MEM_12.

Compares O(1) dict lookup vs O(S) linear scan across varying Segment Table
sizes (S) and request batch sizes (N), measuring wall-clock latency,
throughput (translations/sec), and peak heap allocation via tracemalloc.

Run from repository root:
    python3 scripts/benchmark.py
"""

from __future__ import annotations

import csv
import random
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.segmentation_core import (
    AccessMode,
    PrivilegeLevel,
    SegmentEntry,
    SegmentTable,
    detect_overlaps,
    translate_address,
)


def make_synthetic_table(num_segments: int) -> SegmentTable:
    """Create num_segments contiguous non-overlapping valid segments."""
    seg_limit = 256
    entries = []
    for s in range(num_segments):
        perm = "R-X" if s % 4 == 0 else ("R--" if s % 4 == 3 else "RW-")
        entries.append(
            SegmentEntry(
                segment_id=s,
                name=f"SEG_{s}",
                base=s * (seg_limit + 64),  # leave 64B gaps to simulate fragmentation
                limit=seg_limit,
                permissions=perm,
                valid=True,
                privilege=PrivilegeLevel.USER,
            )
        )
    ram_size = num_segments * (seg_limit + 64) + 1024
    return SegmentTable(entries=entries, physical_memory_size=ram_size, strict=True)


def make_requests(num_segments: int, count: int, seed: int = 42) -> list[tuple[int, int, AccessMode]]:
    rng = random.Random(seed)
    reqs: list[tuple[int, int, AccessMode]] = []
    for _ in range(count):
        # 80% valid-range segment IDs, 10% worst-case last segment, 10% missing segment
        r = rng.random()
        if r < 0.8:
            seg = rng.randrange(num_segments)
        elif r < 0.9:
            seg = num_segments - 1
        else:
            seg = num_segments + 5
        off = rng.randrange(300)  # mixes valid (<256) and bounds-fault (>=256)
        acc = rng.choice((AccessMode.READ, AccessMode.WRITE, AccessMode.EXEC))
        reqs.append((seg, off, acc))
    return reqs


def run_benchmark() -> list[dict[str, object]]:
    configs = [
        (5, 10_000),
        (50, 10_000),
        (200, 10_000),
        (1000, 10_000),
        (16, 1_000),
        (16, 50_000),
        (16, 100_000),
    ]
    repeats = 3
    rows: list[dict[str, object]] = []

    for seg_count, req_count in configs:
        table = make_synthetic_table(seg_count)
        reqs = make_requests(seg_count, req_count, seed=100 + seg_count)

        # Measure overlap check once
        t0 = time.perf_counter_ns()
        _ = detect_overlaps(table.entries)
        overlap_us = (time.perf_counter_ns() - t0) / 1_000.0

        for strategy in ("dict", "linear"):
            # Separate tracemalloc probe so timing numbers are not distorted by allocator hooks
            probe_n = min(req_count, 500)
            tracemalloc.start()
            for seg, off, acc in reqs[:probe_n]:
                translate_address(
                    table, seg, off, acc, PrivilegeLevel.USER, strategy=strategy, include_trace=False
                )
            _, peak = tracemalloc.get_traced_memory()
            peak_kb = peak / 1024.0
            tracemalloc.stop()

            durations_ms: list[float] = []
            for _ in range(repeats):
                start_ns = time.perf_counter_ns()
                ok_hits = 0
                for seg, off, acc in reqs:
                    res = translate_address(
                        table,
                        seg,
                        off,
                        acc,
                        PrivilegeLevel.USER,
                        strategy=strategy,
                        include_trace=False,
                    )
                    if res.ok:
                        ok_hits += 1
                elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
                durations_ms.append(elapsed_ms)

            median_ms = statistics.median(durations_ms)
            throughput = req_count / (median_ms / 1000.0) if median_ms > 0 else 0.0
            avg_us = (median_ms * 1000.0) / req_count
            rows.append(
                {
                    "segments_S": seg_count,
                    "requests_N": req_count,
                    "strategy": strategy,
                    "median_ms": round(median_ms, 2),
                    "min_ms": round(min(durations_ms), 2),
                    "max_ms": round(max(durations_ms), 2),
                    "avg_us_per_req": round(avg_us, 3),
                    "throughput_req_per_s": int(round(throughput)),
                    "peak_heap_kb": round(peak_kb, 1),
                    "overlap_check_us": round(overlap_us, 2),
                }
            )
            print(
                f"S={seg_count:<4} N={req_count:<6} [{strategy:<6}] "
                f"median={median_ms:>7.2f} ms | {avg_us:>6.3f} us/req | "
                f"{int(round(throughput)):>9,} req/s | peak={peak_kb:>6.1f} KB",
                flush=True,
            )
    return rows


def main() -> int:
    out_dir = REPO_ROOT / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = run_benchmark()

    csv_path = out_dir / "benchmark_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    md_lines = [
        "# Kết quả Benchmark OS_MEM_12",
        "",
        f"- Python: `{sys.version.split()[0]}`",
        "- Phương pháp: `repeats = 3`, lấy `median_ms` bằng `time.perf_counter_ns()`; đo bộ nhớ đỉnh bằng `tracemalloc` (`include_trace=False` để đo đúng chi phí dịch địa chỉ lõi).",
        "",
        "| S (Segments) | N (Requests) | Chiến lược | Median (ms) | µs / truy vấn | Throughput (req/s) | Peak Heap (KB) | Overlap Check (µs) |",
        "|---:|---:|---|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        md_lines.append(
            f"| {r['segments_S']} | {r['requests_N']:,} | `{r['strategy']}` | "
            f"{r['median_ms']:.2f} | {r['avg_us_per_req']:.3f} | "
            f"{r['throughput_req_per_s']:,} | {r['peak_heap_kb']:.1f} | {r['overlap_check_us']:.2f} |"
        )
    (out_dir / "benchmark_summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Saved: {csv_path} and {out_dir / 'benchmark_summary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
