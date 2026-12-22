"""Zero-dependency HTTP server & JSON API for the OS_MEM_12 Web GUI.

Run from the repository root:
    python3 -m src.server --port 8000
"""

from __future__ import annotations

import argparse
import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .csv_io import (
    format_results_csv,
    load_requests_csv,
    load_segments_csv,
    parse_requests_csv_text,
    parse_segments_csv_text,
)
from .segmentation_core import (
    PrivilegeLevel,
    SegmentEntry,
    SegmentTable,
    SegmentTableError,
    parse_int_flexible,
    translate_address,
    translate_batch,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = Path(__file__).resolve().parent / "web"
INPUT_DIR = REPO_ROOT / "input"

PRESETS: dict[str, dict[str, Any]] = {
    "demo_all": {
        "id": "demo_all",
        "title": "Demo tổng hợp (Khuyên dùng)",
        "description": "Bảng chuẩn 8 segment (RAM 8192 B) kèm 12 truy vấn thường, biên, off-by-one, bảo vệ R/W/X và đặc quyền.",
        "segments_file": "segments_normal.csv",
        "requests_file": "requests_demo_all.csv",
        "ram_size": 8192,
        "strict": False,
    },
    "normal": {
        "id": "normal",
        "title": "Truy cập hợp lệ (Normal)",
        "description": "Tất cả truy vấn hợp lệ trên CODE, DATA, STACK, HEAP, SHARED_RO, KERNEL_DATA (gồm offset hex 0x100).",
        "segments_file": "segments_normal.csv",
        "requests_file": "requests_normal.csv",
        "ram_size": 8192,
        "strict": False,
    },
    "boundary": {
        "id": "boundary",
        "title": "Kiểm thử biên (Boundary & Off-by-one)",
        "description": "Kiểm tra offset=0, offset=limit-1, offset=limit, HEAP liền kề STACK, limit=0 và offset âm.",
        "segments_file": "segments_normal.csv",
        "requests_file": "requests_boundary.csv",
        "ram_size": 8192,
        "strict": False,
    },
    "protection": {
        "id": "protection",
        "title": "Bảo vệ vùng nhớ (Protection & Faults)",
        "description": "Kiểm tra ghi CODE, thực thi DATA/HEAP, ghi SHARED_RO, USER đọc KERNEL, valid=0 và định dạng sai.",
        "segments_file": "segments_normal.csv",
        "requests_file": "requests_protection.csv",
        "ram_size": 8192,
        "strict": False,
    },
    "overlap": {
        "id": "overlap",
        "title": "Lỗi chồng lấn & vượt RAM (Diagnostic)",
        "description": "Bảng segment cấu hình lỗi để minh họa phát hiện overlap vùng nhớ và segment vượt biên RAM.",
        "segments_file": "segments_overlap_fault.csv",
        "requests_file": "requests_normal.csv",
        "ram_size": 8192,
        "strict": False,
    },
}


def _table_from_payload(payload: dict[str, Any]) -> SegmentTable:
    ram_size = parse_int_flexible(payload.get("ram_size", 8192), "ram_size")
    strict = bool(payload.get("strict", False))

    if "segments_csv" in payload and payload["segments_csv"]:
        return parse_segments_csv_text(
            str(payload["segments_csv"]),
            physical_memory_size=ram_size,
            strict=strict,
        )

    raw_segments = payload.get("segments")
    if not isinstance(raw_segments, list) or not raw_segments:
        raise SegmentTableError("Danh sách segments bị rỗng hoặc không hợp lệ.")

    entries: list[SegmentEntry] = []
    for idx, item in enumerate(raw_segments, start=1):
        try:
            entries.append(
                SegmentEntry(
                    segment_id=parse_int_flexible(item.get("segment_id"), "segment_id"),
                    name=str(item.get("name", "")),
                    base=parse_int_flexible(item.get("base"), "base"),
                    limit=parse_int_flexible(item.get("limit"), "limit"),
                    permissions=str(item.get("permissions", "RW-")),
                    valid=bool(item.get("valid", True)),
                    privilege=PrivilegeLevel.parse(str(item.get("privilege", "USER"))),
                )
            )
        except ValueError as exc:
            raise SegmentTableError(f"Segment dòng #{idx} không hợp lệ: {exc}") from exc

    return SegmentTable(entries=entries, physical_memory_size=ram_size, strict=strict)


def _summarize_batch(results: list[Any]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    ok_count = 0
    for r in results:
        code = r.fault_code.value
        counts[code] = counts.get(code, 0) + 1
        if r.ok:
            ok_count += 1
    total = len(results)
    fault_count = total - ok_count
    return {
        "total": total,
        "ok": ok_count,
        "fault": fault_count,
        "fault_rate": round((fault_count / total) * 100.0, 2) if total else 0.0,
        "by_code": counts,
    }


class SimulatorHandler(BaseHTTPRequestHandler):
    """HTTP handler serving REST API endpoints and static web assets."""

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep console output clean and readable
        print(f"[HTTP] {self.address_string()} - {fmt % args}")

    def _send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_text(
        self, text: str, content_type: str, filename: str | None = None
    ) -> None:
        body = text.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 5 * 1024 * 1024:
            raise ValueError("Payload vượt quá giới hạn 5 MB.")
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON body phải là một object.")
        return data

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            self._send_json({"status": "ok", "app": "OS_MEM_12"})
            return

        if path == "/api/presets":
            items = []
            for key, meta in PRESETS.items():
                seg_path = INPUT_DIR / meta["segments_file"]
                req_path = INPUT_DIR / meta["requests_file"]
                table = load_segments_csv(
                    seg_path,
                    physical_memory_size=meta["ram_size"],
                    strict=meta["strict"],
                )
                requests = load_requests_csv(req_path)
                items.append(
                    {
                        "id": key,
                        "title": meta["title"],
                        "description": meta["description"],
                        "ram_size": meta["ram_size"],
                        "strict": meta["strict"],
                        "segments": [e.to_dict() for e in table.entries],
                        "requests": requests,
                        "analysis": table.analyze().to_dict(),
                    }
                )
            self._send_json({"presets": items})
            return

        if path == "/api/preset/" or path.startswith("/api/presets/"):
            preset_id = path.rsplit("/", 1)[-1]
            meta = PRESETS.get(preset_id)
            if not meta:
                self._send_json({"error": f"Không tìm thấy preset: {preset_id}"}, 404)
                return
            table = load_segments_csv(
                INPUT_DIR / meta["segments_file"],
                physical_memory_size=meta["ram_size"],
                strict=meta["strict"],
            )
            requests = load_requests_csv(INPUT_DIR / meta["requests_file"])
            self._send_json(
                {
                    "id": preset_id,
                    "title": meta["title"],
                    "description": meta["description"],
                    "ram_size": meta["ram_size"],
                    "strict": meta["strict"],
                    "segments": [e.to_dict() for e in table.entries],
                    "requests": requests,
                    "analysis": table.analyze().to_dict(),
                }
            )
            return

        # Serve static frontend files safely from WEB_DIR
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        candidate = (WEB_DIR / rel).resolve()
        if not str(candidate).startswith(str(WEB_DIR.resolve())) or not candidate.is_file():
            self._send_json({"error": "Not found"}, 404)
            return
        mime, _ = mimetypes.guess_type(str(candidate))
        content = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            payload = self._read_json()

            if path == "/api/analyze":
                table = _table_from_payload(payload)
                self._send_json(table.to_dict())
                return

            if path == "/api/translate":
                table = _table_from_payload(payload)
                req = payload.get("request") or {}
                strategy = str(payload.get("strategy", "dict"))
                res = translate_address(
                    table=table,
                    segment_id=req.get("segment_id"),
                    offset=req.get("offset"),
                    access_mode=req.get("access_mode", "R"),
                    caller_mode=req.get("caller_mode", "USER"),
                    request_id=str(req.get("request_id", "SINGLE")),
                    strategy="linear" if strategy == "linear" else "dict",
                    include_trace=True,
                )
                self._send_json(
                    {
                        "result": res.to_dict(),
                        "analysis": table.analyze().to_dict(),
                    }
                )
                return

            if path == "/api/batch":
                table = _table_from_payload(payload)
                if payload.get("requests_csv"):
                    requests = parse_requests_csv_text(str(payload["requests_csv"]))
                else:
                    raw_reqs = payload.get("requests", [])
                    if not isinstance(raw_reqs, list):
                        raise ValueError("Danh sách requests phải là mảng JSON.")
                    requests = raw_reqs
                strategy = str(payload.get("strategy", "dict"))
                results = translate_batch(
                    table=table,
                    requests=requests,
                    strategy="linear" if strategy == "linear" else "dict",
                    include_trace=True,
                )
                self._send_json(
                    {
                        "results": [r.to_dict() for r in results],
                        "summary": _summarize_batch(results),
                        "analysis": table.analyze().to_dict(),
                        "csv": format_results_csv(results),
                    }
                )
                return

            if path == "/api/export-csv":
                table = _table_from_payload(payload)
                requests = (
                    parse_requests_csv_text(str(payload["requests_csv"]))
                    if payload.get("requests_csv")
                    else payload.get("requests", [])
                )
                results = translate_batch(table, requests, include_trace=False)
                self._send_text(
                    format_results_csv(results),
                    "text/csv; charset=utf-8",
                    filename="trace_output.csv",
                )
                return

            self._send_json({"error": f"Không hỗ trợ endpoint: {path}"}, 404)
        except (SegmentTableError, ValueError, json.JSONDecodeError) as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            self._send_json({"error": f"Lỗi máy chủ: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)


def create_server(host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), SimulatorHandler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chạy Web GUI cho OS_MEM_12.")
    parser.add_argument("--host", default="127.0.0.1", help="Host lắng nghe (mặc định: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8000, help="Cổng HTTP (mặc định: 8000).")
    args = parser.parse_args(argv)

    server = create_server(host=args.host, port=args.port)
    print(f"OS_MEM_12 Web GUI đang chạy tại http://{args.host}:{args.port}")
    print("Nhấn Ctrl+C để dừng server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
