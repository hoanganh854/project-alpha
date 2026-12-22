"""Oracle, boundary, protection, overlap, CSV, invariant, and HTTP API tests for OS_MEM_12."""

from __future__ import annotations

import json
import random
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from src.csv_io import (
    format_results_csv,
    load_requests_csv,
    load_segments_csv,
    parse_requests_csv_text,
    parse_segments_csv_text,
)
from src.segmentation_core import (
    AccessMode,
    FaultCode,
    PrivilegeLevel,
    SegmentEntry,
    SegmentTable,
    SegmentTableError,
    detect_overlaps,
    translate_address,
    translate_batch,
)
from src.server import create_server

REPO_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = REPO_ROOT / "input"


def hand_oracle_translate(
    segments_by_id: dict[int, tuple[int, int, str, bool, str]],
    ram_size: int,
    seg_id: int,
    offset: int,
    access: str,
    caller: str = "USER",
) -> tuple[str, int | None]:
    """Minimal textbook oracle implemented independently of SegmentTable."""
    if seg_id < 0 or offset < 0:
        return ("INVALID_ADDRESS_FORMAT", None)
    if seg_id not in segments_by_id:
        return ("SEGMENT_NOT_FOUND", None)
    base, limit, perms, valid, priv = segments_by_id[seg_id]
    if not valid:
        return ("SEGMENT_INVALID", None)
    if caller == "USER" and priv == "KERNEL":
        return ("PRIVILEGE_VIOLATION", None)
    if limit == 0 or offset >= limit:
        return ("SEGMENT_FAULT_BOUNDS", None)
    if access not in perms:
        return ("PROTECTION_FAULT", None)
    pa = base + offset
    if pa >= ram_size:
        return ("PHYSICAL_OUT_OF_BOUNDS", None)
    return ("OK", pa)


class TestSegmentationOracle(unittest.TestCase):
    def setUp(self) -> None:
        self.table = load_segments_csv(
            INPUT_DIR / "segments_normal.csv", physical_memory_size=8192, strict=True
        )
        self.oracle_map = {
            0: (1400, 1000, "R-X", True, "USER"),
            1: (6300, 400, "RW-", True, "USER"),
            2: (4300, 400, "RW-", True, "USER"),
            3: (3200, 1100, "RW-", True, "USER"),
            4: (4700, 1000, "R--", True, "USER"),
            5: (0, 1024, "RW-", True, "KERNEL"),
            6: (7200, 500, "RW-", False, "USER"),
            7: (7800, 0, "RW-", True, "USER"),
        }

    def test_normal_dataset_matches_hand_oracle(self) -> None:
        reqs = load_requests_csv(INPUT_DIR / "requests_normal.csv")
        results = translate_batch(self.table, reqs)
        expected = [
            ("N01", FaultCode.OK, 1400),       # 1400 + 0
            ("N02", FaultCode.OK, 1619),       # 1400 + 219
            ("N03", FaultCode.OK, 6450),       # 6300 + 150
            ("N04", FaultCode.OK, 4620),       # 4300 + 320
            ("N05", FaultCode.OK, 4224),       # 3200 + 1024
            ("N06", FaultCode.OK, 5212),       # 4700 + 512
            ("N07", FaultCode.OK, 64),         # 0 + 64 (KERNEL)
            ("N08", FaultCode.OK, 1656),       # 1400 + 0x100(256)
        ]
        self.assertEqual(len(results), len(expected))
        for res, (req_id, code, pa) in zip(results, expected):
            self.assertEqual(res.request_id, req_id)
            self.assertEqual(res.fault_code, code)
            self.assertEqual(res.physical_address, pa)

    def test_boundary_dataset_and_off_by_one(self) -> None:
        reqs = load_requests_csv(INPUT_DIR / "requests_boundary.csv")
        results = translate_batch(self.table, reqs)
        expected = [
            ("B01", FaultCode.OK, 1400),
            ("B02", FaultCode.OK, 2399),
            ("B03", FaultCode.SEGMENT_FAULT_BOUNDS, None),
            ("B04", FaultCode.OK, 6699),
            ("B05", FaultCode.SEGMENT_FAULT_BOUNDS, None),
            ("B06", FaultCode.OK, 4299),
            ("B07", FaultCode.SEGMENT_FAULT_BOUNDS, None),
            ("B08", FaultCode.SEGMENT_FAULT_BOUNDS, None),
            ("B09", FaultCode.INVALID_ADDRESS_FORMAT, None),
            ("B10", FaultCode.SEGMENT_FAULT_BOUNDS, None),
        ]
        for res, (req_id, code, pa) in zip(results, expected):
            self.assertEqual(res.request_id, req_id)
            self.assertEqual(res.fault_code, code)
            self.assertEqual(res.physical_address, pa)
            if code != FaultCode.OK:
                self.assertIsNone(res.physical_address)

    def test_protection_and_error_handling_dataset(self) -> None:
        reqs = load_requests_csv(INPUT_DIR / "requests_protection.csv")
        results = translate_batch(self.table, reqs)
        expected_codes = {
            "P01": FaultCode.PROTECTION_FAULT,
            "P02": FaultCode.PROTECTION_FAULT,
            "P03": FaultCode.PROTECTION_FAULT,
            "P04": FaultCode.PROTECTION_FAULT,
            "P05": FaultCode.PRIVILEGE_VIOLATION,
            "P06": FaultCode.SEGMENT_INVALID,
            "P07": FaultCode.SEGMENT_NOT_FOUND,
            "P08": FaultCode.INVALID_ADDRESS_FORMAT,
            "P09": FaultCode.INVALID_ADDRESS_FORMAT,
            "P10": FaultCode.INVALID_ADDRESS_FORMAT,
        }
        for res in results:
            self.assertEqual(res.fault_code, expected_codes[res.request_id])
            self.assertIsNone(res.physical_address)
            self.assertEqual(res.status, "FAULT")

    def test_check_ordering_precedence(self) -> None:
        """Verify privilege precedes bounds, and bounds precedes permission check."""
        # USER accessing KERNEL with out-of-bounds offset and forbidden X -> PRIVILEGE_VIOLATION
        r1 = translate_address(self.table, 5, 5000, AccessMode.EXEC, PrivilegeLevel.USER)
        self.assertEqual(r1.fault_code, FaultCode.PRIVILEGE_VIOLATION)

        # USER accessing valid segment CODE (R-X) with offset=limit AND write -> SEGMENT_FAULT_BOUNDS
        r2 = translate_address(self.table, 0, 1000, AccessMode.WRITE, PrivilegeLevel.USER)
        self.assertEqual(r2.fault_code, FaultCode.SEGMENT_FAULT_BOUNDS)

        # Invalid segment with out-of-bounds offset -> SEGMENT_INVALID
        r3 = translate_address(self.table, 6, 9999, AccessMode.WRITE, PrivilegeLevel.USER)
        self.assertEqual(r3.fault_code, FaultCode.SEGMENT_INVALID)

    def test_physical_ram_upper_bound_fault(self) -> None:
        """Diagnostic table with segment extending beyond RAM blocks PA >= ram_size."""
        table = SegmentTable(
            entries=[SegmentEntry(0, "OVER", base=7900, limit=600, permissions="RW-")],
            physical_memory_size=8192,
            strict=False,
        )
        ok_res = translate_address(table, 0, 291, "R")  # 7900 + 291 = 8191 (last RAM byte)
        self.assertEqual(ok_res.fault_code, FaultCode.OK)
        self.assertEqual(ok_res.physical_address, 8191)

        fault_res = translate_address(table, 0, 292, "R")  # 7900 + 292 = 8192 (out of RAM)
        self.assertEqual(fault_res.fault_code, FaultCode.PHYSICAL_OUT_OF_BOUNDS)
        self.assertIsNone(fault_res.physical_address)

    def test_randomized_equivalence_oracle_dict_vs_linear(self) -> None:
        """Cross-check 500 deterministic random queries against oracle + both lookup strategies."""
        rng = random.Random(202612)
        for i in range(500):
            seg_id = rng.choice([-1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 99])
            offset = rng.choice([-5, 0, 1, 100, 399, 400, 999, 1000, 1099, 1100, 1500])
            access = rng.choice(["R", "W", "X"])
            caller = rng.choice(["USER", "KERNEL"])

            exp_code, exp_pa = hand_oracle_translate(
                self.oracle_map, 8192, seg_id, offset, access, caller
            )
            r_dict = translate_address(
                self.table, seg_id, offset, access, caller, request_id=f"D-{i}", strategy="dict"
            )
            r_lin = translate_address(
                self.table, seg_id, offset, access, caller, request_id=f"L-{i}", strategy="linear"
            )

            self.assertEqual(r_dict.fault_code.value, exp_code)
            self.assertEqual(r_dict.physical_address, exp_pa)
            self.assertEqual(r_lin.fault_code, r_dict.fault_code)
            self.assertEqual(r_lin.physical_address, r_dict.physical_address)


class TestMemoryLayoutAndOverlap(unittest.TestCase):
    def test_normal_memory_partition_invariant(self) -> None:
        table = load_segments_csv(INPUT_DIR / "segments_normal.csv", physical_memory_size=8192)
        analysis = table.analyze()
        self.assertEqual(len(analysis.overlaps), 0)
        self.assertEqual(len(analysis.out_of_ram_segments), 0)
        self.assertTrue(
            all(iv.kind == "allocated" for iv in analysis.merged_intervals),
            "Contiguous non-overlapping segments must be labeled 'allocated', not 'overlap'",
        )
        self.assertEqual(
            analysis.total_allocated_bytes + analysis.total_free_bytes,
            analysis.physical_memory_size,
        )
        # Hand-calculated: active valid segments = [0,1024), [1400,2400), [3200,5700), [6300,6700)
        # Allocated = 1024 + 1000 + 2500 + 400 = 4924; Free = 8192 - 4924 = 3268
        self.assertEqual(analysis.total_allocated_bytes, 4924)
        self.assertEqual(analysis.total_free_bytes, 3268)
        self.assertEqual(analysis.free_hole_count, 4)
        self.assertEqual(analysis.largest_free_hole, 1492)  # [6700, 8192)
        self.assertAlmostEqual(
            analysis.external_fragmentation_ratio, 1.0 - (1492 / 3268), places=6
        )

    def test_overlap_detection_and_strict_rejection(self) -> None:
        diag = load_segments_csv(
            INPUT_DIR / "segments_overlap_fault.csv",
            physical_memory_size=8192,
            strict=False,
        )
        analysis = diag.analyze()
        self.assertEqual(len(analysis.overlaps), 2)
        self.assertEqual(
            (analysis.overlaps[0].segment_a, analysis.overlaps[0].segment_b,
             analysis.overlaps[0].overlap_start, analysis.overlaps[0].overlap_end),
            (0, 1, 1800, 2400),
        )
        self.assertEqual(
            (analysis.overlaps[1].segment_a, analysis.overlaps[1].segment_b,
             analysis.overlaps[1].overlap_start, analysis.overlaps[1].overlap_end),
            (2, 3, 4600, 4700),
        )
        self.assertEqual(analysis.out_of_ram_segments, (9,))
        self.assertEqual(
            analysis.total_allocated_bytes + analysis.total_free_bytes,
            8192,
        )

        with self.assertRaises(SegmentTableError):
            load_segments_csv(
                INPUT_DIR / "segments_overlap_fault.csv",
                physical_memory_size=8192,
                strict=True,
            )

    def test_contiguous_segments_do_not_overlap(self) -> None:
        entries = [
            SegmentEntry(0, "A", base=100, limit=200),
            SegmentEntry(1, "B", base=300, limit=200),
        ]
        self.assertEqual(detect_overlaps(entries), ())

    def test_duplicate_segment_id_rejected(self) -> None:
        with self.assertRaises(SegmentTableError):
            SegmentTable(
                entries=[
                    SegmentEntry(0, "A", base=0, limit=100),
                    SegmentEntry(0, "B", base=200, limit=100),
                ]
            )


class TestCsvAndApi(unittest.TestCase):
    def test_csv_roundtrip_and_validation(self) -> None:
        table = load_segments_csv(INPUT_DIR / "segments_normal.csv")
        reqs = parse_requests_csv_text(
            "request_id,segment_id,offset,access_mode,caller_mode,note\n"
            "T1,0,10,R,USER,ok\n"
            "T2,0,bad,R,USER,bad offset\n"
        )
        results = translate_batch(table, reqs)
        csv_text = format_results_csv(results)
        self.assertIn("T1,0,10,R,USER,OK,OK,CODE,1400,1000,R-X,1410,0x582", csv_text)
        self.assertIn("INVALID_ADDRESS_FORMAT", csv_text)

        with self.assertRaises(SegmentTableError):
            parse_segments_csv_text("segment_id,name\n0,ONLY_NAME\n")

    def test_http_api_endpoints(self) -> None:
        server = create_server(host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{port}"
        try:
            with urllib.request.urlopen(f"{base_url}/api/health") as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(json.loads(resp.read())["status"], "ok")

            with urllib.request.urlopen(f"{base_url}/api/presets") as resp:
                presets = json.loads(resp.read())["presets"]
                self.assertGreaterEqual(len(presets), 4)
                normal_segs = presets[0]["segments"]

            req_body = json.dumps(
                {
                    "ram_size": 8192,
                    "strict": True,
                    "segments": normal_segs,
                    "request": {
                        "segment_id": "0",
                        "offset": "219",
                        "access_mode": "X",
                        "caller_mode": "USER",
                    },
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                f"{base_url}/api/translate",
                data=req_body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                payload = json.loads(resp.read())
                self.assertEqual(payload["result"]["fault_code"], "OK")
                self.assertEqual(payload["result"]["physical_address"], 1619)
                self.assertEqual(len(payload["result"]["trace"]), 8)

            # Strict mode rejects overlapping segment table with HTTP 400
            bad_body = json.dumps(
                {
                    "ram_size": 8192,
                    "strict": True,
                    "segments": [
                        {"segment_id": 0, "name": "A", "base": 100, "limit": 500, "permissions": "RW-", "valid": True},
                        {"segment_id": 1, "name": "B", "base": 400, "limit": 500, "permissions": "RW-", "valid": True},
                    ],
                }
            ).encode("utf-8")
            bad_req = urllib.request.Request(
                f"{base_url}/api/analyze",
                data=bad_body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(bad_req)
            self.assertEqual(ctx.exception.code, 400)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
