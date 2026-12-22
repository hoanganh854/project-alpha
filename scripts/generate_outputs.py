"""Regenerate all sample trace CSVs and ASCII memory maps in output/ from input/."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.cli import render_memory_map_ascii
from src.csv_io import load_requests_csv, load_segments_csv, save_results_csv
from src.segmentation_core import translate_batch


def main() -> int:
    in_dir = REPO_ROOT / "input"
    out_dir = REPO_ROOT / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    normal_table = load_segments_csv(in_dir / "segments_normal.csv", physical_memory_size=8192)
    overlap_table = load_segments_csv(in_dir / "segments_overlap_fault.csv", physical_memory_size=8192)

    pairs = [
        ("requests_normal.csv", "trace_normal.csv"),
        ("requests_boundary.csv", "trace_boundary.csv"),
        ("requests_protection.csv", "trace_protection.csv"),
        ("requests_demo_all.csv", "trace_demo_all.csv"),
    ]
    for req_file, out_file in pairs:
        reqs = load_requests_csv(in_dir / req_file)
        results = translate_batch(normal_table, reqs)
        save_results_csv(results, out_dir / out_file)
        ok = sum(1 for r in results if r.ok)
        print(f"Generated output/{out_file}: {len(results)} rows ({ok} OK, {len(results) - ok} FAULT)")

    (out_dir / "memory_map_normal.txt").write_text(
        render_memory_map_ascii(normal_table) + "\n", encoding="utf-8"
    )
    (out_dir / "memory_map_overlap.txt").write_text(
        render_memory_map_ascii(overlap_table) + "\n", encoding="utf-8"
    )
    print("Generated output/memory_map_normal.txt and output/memory_map_overlap.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
