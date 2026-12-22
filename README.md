# OS_MEM_12 — Mô phỏng Segmentation và Dịch địa chỉ logic

> **Đề tài:** `OS_MEM_12` — Nhập segment/base/limit và logical address; dịch địa chỉ, phát hiện segmentation fault và minh họa bảo vệ vùng nhớ.  
> **Học phần:** Hệ điều hành (Operating Systems)  
> **Repository:** https://github.com/lat71920-sudo/project-alpha  
> **Video demo:** `[ĐIỀN LINK VIDEO DEMO CÔNG KHAI]`

## 1. Tính năng chính

- **Lõi thuật toán thuần (`src/segmentation_core.py`)** không phụ thuộc GUI hay HTTP:
  - Dịch địa chỉ logic `<segment_id, offset>` sang địa chỉ vật lý `PA = base[s] + offset` (hỗ trợ cả hệ thập phân và hex `0x...`).
  - Pipeline kiểm tra **8 bước tất định** (*fail-closed*: luôn trả về `physical_address = None` khi lỗi):
    1. Kiểm tra định dạng và miền giá trị (`s >= 0`, `d >= 0`, quyền `R/W/X`, mức đặc quyền `USER/KERNEL`).
    2. Tra cứu bảng segment (`STBR/STLR`) với 2 chiến lược để đối sánh hiệu năng: `dict` (`O(1)`) và `linear` (`O(S)`).
    3. Kiểm tra bit hợp lệ (`valid == 1`).
    4. Kiểm tra đặc quyền CPU (`USER` không được truy cập segment `KERNEL`).
    5. Kiểm tra giới hạn nghiêm ngặt `0 <= offset < limit` (phát hiện lỗi biên *off-by-one* `offset == limit` và `limit == 0`).
    6. Kiểm tra mặt nạ quyền bảo vệ vùng nhớ (`R/W/X` protection).
    7. Cộng địa chỉ `PA = base + offset`.
    8. Kiểm tra tràn bộ nhớ vật lý `PA < physical_memory_size`.
  - Phát hiện chồng lấn vùng nhớ (*overlap detection*) bằng thuật toán duyệt khoảng đã sắp xếp `O(S log S + K)`.
  - Phân tích bản đồ bộ nhớ vật lý: các lỗ trống (*free holes*), lỗ trống lớn nhất và chỉ số phân mảnh ngoài (*external fragmentation ratio*): `F_ext = 1 - (largest_free_hole / total_free_bytes)`.
  - Hai chế độ bảng segment: `strict` (từ chối chồng lấn/vượt RAM) và `diagnostic` (cho phép nạp để trực quan hóa lỗi).
- **Xử lý CSV (`src/csv_io.py`):** Đọc bảng segment CSV, đọc file truy vấn CSV (giữ nguyên chuỗi lỗi định dạng để ghi nhận thành `INVALID_ADDRESS_FORMAT` thay vì crash), xuất file kết quả `trace_*.csv`.
- **CLI (`src/cli.py`):** Dịch đơn lẻ, xử lý batch CSV, vẽ bản đồ bộ nhớ ASCII.
- **Web GUI (`src/server.py` + `src/web/`):** Chạy hoàn toàn bằng thư viện chuẩn Python (`http.server`) và Vanilla HTML/CSS/JS — **không cần cài thêm package**.
- **Kiểm chứng & Benchmark:** Test oracle tính tay độc lập (`tests/test_oracle.py`), kiểm tra ngẫu nhiên 500 truy vấn đối chiếu `oracle` vs `dict` vs `linear`, benchmark hiệu năng & bộ nhớ (`scripts/benchmark.py`).

## 2. Cấu trúc thư mục

```text
project-alpha/
├── README.md
├── .github/workflows/ci.yml        # GitHub Actions chạy test & CLI smoke test
├── docs/
│   └── REPORT_OS_MEM_12.md         # Báo cáo chi tiết 8–12 trang + trả lời Q1–Q6
├── src/
│   ├── __init__.py
│   ├── segmentation_core.py        # Lõi thuật toán thuần
│   ├── csv_io.py                   # Đọc/ghi CSV chuẩn
│   ├── cli.py                      # Giao diện dòng lệnh
│   ├── server.py                   # REST API & static HTTP server (stdlib)
│   └── web/
│       ├── index.html
│       ├── styles.css
│       └── app.js
├── input/
│   ├── segments_normal.csv         # 8 segment chuẩn (CODE/DATA/STACK/HEAP/SHARED/KERNEL/INVALID/EMPTY)
│   ├── segments_overlap_fault.csv  # Bảng lỗi chồng lấn & vượt RAM để chẩn đoán
│   ├── requests_normal.csv         # Truy vấn hợp lệ (gồm offset hex 0x100)
│   ├── requests_boundary.csv       # Truy vấn biên & off-by-one
│   ├── requests_protection.csv     # Truy vấn vi phạm R/W/X, ring, invalid, format sai
│   └── requests_demo_all.csv       # Bộ demo tổng hợp 12 truy vấn
├── output/
│   ├── trace_*.csv                 # Kết quả sinh tự động từ CLI/script
│   ├── memory_map_*.txt            # Bản đồ bộ nhớ ASCII
│   ├── test_report.txt / .json     # Báo cáo kiểm thử
│   └── benchmark_results.csv / benchmark_summary.md
├── tests/
│   ├── test_oracle.py              # Unit, oracle, boundary, protection, overlap, CSV & API tests
│   └── run_tests.py                # Chạy test và xuất report vào output/
└── scripts/
    ├── generate_outputs.py         # Tái tạo toàn bộ output/ từ input/
    └── benchmark.py                # Đo tốc độ, throughput và peak heap
```

## 3. Yêu cầu hệ thống

- **Python 3.10+** (đã kiểm chứng trên Python 3.12).
- **Không yêu cầu cài đặt thư viện bên ngoài (`pip install`).**

## 4. Hướng dẫn chạy nhanh từ repo sạch

```bash
git clone https://github.com/lat71920-sudo/project-alpha.git
cd project-alpha
```

### 4.1. Chạy bộ kiểm thử tự động & xuất báo cáo

```bash
python3 tests/run_tests.py
```

Kết quả được in ra màn hình và lưu tại `output/test_report.txt` và `output/test_report.json`.

### 4.2. Chạy CLI

**Dịch một địa chỉ logic (có trace 8 bước):**
```bash
python3 -m src.cli translate --segments input/segments_normal.csv --seg 0 --offset 219 --access X
```

**Kiểm tra lỗi biên off-by-one (`offset == limit`):**
```bash
python3 -m src.cli translate --segments input/segments_normal.csv --seg 0 --offset 1000 --access R
```

**Chạy hàng loạt (batch) từ CSV và xuất file trace CSV:**
```bash
python3 -m src.cli batch \
  --segments input/segments_normal.csv \
  --requests input/requests_demo_all.csv \
  --output output/trace_demo_all.csv
```

**In bản đồ bộ nhớ vật lý dạng ASCII và thống kê phân mảnh ngoài:**
```bash
python3 -m src.cli map --segments input/segments_normal.csv --ram-size 8192
python3 -m src.cli map --segments input/segments_overlap_fault.csv --ram-size 8192
```

### 4.3. Chạy Web GUI trực quan

```bash
python3 -m src.server --port 8000
```

Mở trình duyệt tại `http://127.0.0.1:8000`. Giao diện cho phép:
- Chọn 5 kịch bản mẫu (`demo_all`, `normal`, `boundary`, `protection`, `overlap`).
- Thêm/xóa segment, đổi RAM size, bật/tắt `Strict` mode, đổi chiến lược tra cứu (`dict` vs `linear`).
- Nạp file CSV (`segments*.csv`, `requests*.csv`) và tải xuống file `trace_*.csv`.
- Nhấp vào từng dòng kết quả Batch để xem **Pipeline 8 bước** và **vị trí trên bản đồ RAM vật lý (SVG)**.

### 4.4. Tái tạo toàn bộ output mẫu & chạy benchmark

```bash
python3 scripts/generate_outputs.py
python3 scripts/benchmark.py
```

## 5. Định dạng CSV đầu vào & đầu ra

### `segments_*.csv`
| Cột | Kiểu | Bắt buộc | Ghi chú |
|---|---|---|---|
| `segment_id` | int ≥ 0 | Có | Mã segment duy nhất |
| `name` | string | Không | Tên hiển thị (mặc định `SEG_<id>`) |
| `base` | int ≥ 0 | Có | Địa chỉ vật lý bắt đầu (dec hoặc `0x...`) |
| `limit` | int ≥ 0 | Có | Độ dài segment (bytes); hợp lệ khi `0 <= offset < limit` |
| `permissions` | string | Không | Mặt nạ quyền `R`/`W`/`X`/`-` (mặc định `RW-`) |
| `valid` | 0/1 | Không | Bit hợp lệ (mặc định `1`) |
| `privilege` | string | Không | `USER` hoặc `KERNEL` (mặc định `USER`) |

### `requests_*.csv`
| Cột | Kiểu | Bắt buộc | Ghi chú |
|---|---|---|---|
| `request_id` | string | Không | Mã truy vấn (tự sinh `REQ-001` nếu bỏ trống) |
| `segment_id` | int/str | Có | Hỗ trợ dec hoặc `0x...`; chuỗi lỗi ghi nhận thành fault |
| `offset` | int/str | Có | Offset logic trong segment |
| `access_mode` | string | Không | `R`/`READ`, `W`/`WRITE`, `X`/`EXEC` (mặc định `R`) |
| `caller_mode` | string | Không | `USER` hoặc `KERNEL` (mặc định `USER`) |
| `note` | string | Không | Ghi chú kịch bản kiểm thử |

### `trace_*.csv` (đầu ra)
`request_id,segment_id,offset,access_mode,caller_mode,status,fault_code,segment_name,base,limit,permissions,physical_address,physical_address_hex,message`

## 6. Tài liệu & Đóng góp

- Báo cáo đầy đủ (Bìa, tóm tắt, Mục 1–7, Q1–Q6, tài liệu tham khảo, khai báo AI): [docs/REPORT_OS_MEM_12.md](docs/REPORT_OS_MEM_12.md).
- Thành viên & phân công: xem bảng placeholder trong Mục 6 của báo cáo.
- Khai báo AI: xem Mục 7.3 của báo cáo.
