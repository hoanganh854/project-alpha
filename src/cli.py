"""Command-line interface for OS_MEM_12: Segmentation & Address Translation simulator.

Usage examples:
    python3 -m src.cli translate --segments input/segments_normal.csv --seg 0 --offset 120 --access R
    python3 -m src.cli batch --segments input/segments_normal.csv --requests input/requests_demo_all.csv --output output/trace_demo_all.csv
    python3 -m src.cli map --segments input/segments_normal.csv --ram-size 8192
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .csv_io import load_requests_csv, load_segments_csv, save_results_csv
from .segmentation_core import SegmentTable, translate_address, translate_batch


def render_memory_map_ascii(table: SegmentTable, width: int = 56) -> str:
    """Render a concise ASCII physical memory map showing segments, holes, and overlaps."""
    analysis = table.analyze()
    ram = analysis.physical_memory_size
    lines = [
        f"=== BẢN ĐỒ BỘ NHỚ VẬT LÝ (RAM = {ram} bytes, STLR = {table.stlr}) ===",
        f"Đã cấp phát (merged): {analysis.total_allocated_bytes} B ({analysis.utilization_ratio * 100:.1f}%) | "
        f"Trống: {analysis.total_free_bytes} B | Số lỗ trống: {analysis.free_hole_count} | "
        f"Phân mảnh ngoài: {analysis.external_fragmentation_ratio * 100:.1f}%",
    ]
    if analysis.overlaps:
        lines.append(f"[CẢNH BÁO] Phát hiện {len(analysis.overlaps)} vùng chồng lấn:")
        for ov in analysis.overlaps:
            lines.append(
                f"  - S{ov.segment_a} ({ov.name_a}) & S{ov.segment_b} ({ov.name_b}): "
                f"[{ov.overlap_start}, {ov.overlap_end}) ({ov.overlap_size} B)"
            )
    if analysis.out_of_ram_segments:
        lines.append(
            f"[CẢNH BÁO] Segment vượt biên RAM: {list(analysis.out_of_ram_segments)}"
        )

    events = sorted(
        list(analysis.merged_intervals) + list(analysis.free_intervals),
        key=lambda iv: (iv.start, iv.end),
    )
    lines.append("")
    for iv in events:
        bar_len = max(1, round((iv.size / ram) * width))
        fill = "░" if iv.kind == "free" else ("▓" if iv.kind == "overlap" else "█")
        tag = iv.label if iv.kind != "free" else "FREE HOLE"
        lines.append(
            f"[{iv.start:>5} .. {iv.end - 1:>5}] ({iv.size:>4} B) "
            f"{fill * min(bar_len, width):<{min(width, 28)}} {tag}"
        )
    return "\n".join(lines)


def _print_result(result, as_json: bool = False) -> None:
    if as_json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return
    status_icon = "OK" if result.ok else "FAULT"
    pa_display = (
        f"{result.physical_address} (0x{result.physical_address:X})"
        if result.physical_address is not None
        else "NONE (blocked)"
    )
    print(f"[{status_icon}] {result.fault_code.value} | PA = {pa_display}")
    print(f"  {result.message}")
    if result.trace:
        print("  --- Trace từng bước ---")
        for step in result.trace:
            mark = "PASS" if step.passed else "FAIL"
            print(f"  {step.step}. [{mark}] {step.stage}: {step.detail}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="os-mem-12",
        description="OS_MEM_12 — Bộ mô phỏng Segmentation & Dịch địa chỉ logic (thuần Python).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # translate
    p_tr = sub.add_parser("translate", help="Dịch một địa chỉ logic <segment, offset>.")
    p_tr.add_argument("--segments", required=True, help="Đường dẫn file CSV bảng segment.")
    p_tr.add_argument("--seg", required=True, help="Segment ID (thập phân hoặc 0x...).")
    p_tr.add_argument("--offset", required=True, help="Offset (thập phân hoặc 0x...).")
    p_tr.add_argument("--access", default="R", help="Quyền truy cập: R/W/X (mặc định: R).")
    p_tr.add_argument("--caller", default="USER", help="Chế độ gọi: USER hoặc KERNEL.")
    p_tr.add_argument("--ram-size", type=int, default=8192, help="Dung lượng RAM vật lý (bytes).")
    p_tr.add_argument("--strict", action="store_true", help="Từ chối bảng segment chồng lấn/vượt RAM.")
    p_tr.add_argument("--strategy", choices=["dict", "linear"], default="dict")
    p_tr.add_argument("--json", action="store_true", help="In kết quả dạng JSON.")

    # batch
    p_bt = sub.add_parser("batch", help="Dịch hàng loạt truy vấn từ CSV và xuất file trace CSV.")
    p_bt.add_argument("--segments", required=True, help="Đường dẫn file CSV bảng segment.")
    p_bt.add_argument("--requests", required=True, help="Đường dẫn file CSV truy vấn.")
    p_bt.add_argument("--output", default="", help="Đường dẫn file CSV kết quả đầu ra.")
    p_bt.add_argument("--ram-size", type=int, default=8192, help="Dung lượng RAM vật lý (bytes).")
    p_bt.add_argument("--strict", action="store_true", help="Từ chối bảng segment chồng lấn/vượt RAM.")
    p_bt.add_argument("--strategy", choices=["dict", "linear"], default="dict")
    p_bt.add_argument("--quiet", action="store_true", help="Chỉ in thống kê tổng kết.")

    # map
    p_mp = sub.add_parser("map", help="Hiển thị bản đồ bộ nhớ vật lý dạng ASCII và thống kê phân mảnh.")
    p_mp.add_argument("--segments", required=True, help="Đường dẫn file CSV bảng segment.")
    p_mp.add_argument("--ram-size", type=int, default=8192, help="Dung lượng RAM vật lý (bytes).")
    p_mp.add_argument("--strict", action="store_true")
    p_mp.add_argument("--json", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        table = load_segments_csv(
            args.segments,
            physical_memory_size=args.ram_size,
            strict=args.strict,
        )
    except Exception as exc:
        print(f"LỖI nạp bảng segment: {exc}", file=sys.stderr)
        return 2

    if args.command == "translate":
        res = translate_address(
            table=table,
            segment_id=args.seg,
            offset=args.offset,
            access_mode=args.access,
            caller_mode=args.caller,
            strategy=args.strategy,
        )
        _print_result(res, as_json=args.json)
        return 0 if res.ok else 1

    if args.command == "batch":
        try:
            requests = load_requests_csv(args.requests)
        except Exception as exc:
            print(f"LỖI nạp file truy vấn: {exc}", file=sys.stderr)
            return 2

        results = translate_batch(table, requests, strategy=args.strategy)
        ok_count = sum(1 for r in results if r.ok)
        fault_count = len(results) - ok_count

        if not args.quiet:
            print(f"{'REQ_ID':<8} {'LOGICAL':<12} {'ACC':<4} {'RING':<6} {'STATUS':<6} {'FAULT_CODE':<24} {'PA':<10}")
            print("-" * 80)
            for r in results:
                log_str = f"<{r.segment_id},{r.offset}>"
                pa_str = f"{r.physical_address}" if r.physical_address is not None else "NONE"
                print(
                    f"{r.request_id:<8} {log_str:<12} {r.access_mode:<4} {r.caller_mode:<6} "
                    f"{r.status:<6} {r.fault_code.value:<24} {pa_str:<10}"
                )
            print("-" * 80)

        rate = (fault_count / len(results) * 100.0) if results else 0.0
        print(f"Tổng: {len(results)} | OK: {ok_count} | FAULT: {fault_count} ({rate:.1f}%)")

        if args.output:
            saved = save_results_csv(results, Path(args.output))
            print(f"Đã xuất CSV kết quả: {saved}")
        return 0

    if args.command == "map":
        if args.json:
            print(json.dumps(table.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(render_memory_map_ascii(table))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
