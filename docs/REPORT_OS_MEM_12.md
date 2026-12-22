# BÁO CÁO ĐỒ ÁN MÔN HỆ ĐIỀU HÀNH

## ĐỀ TÀI `OS_MEM_12`: SEGMENTATION VÀ ĐỊA CHỈ LOGIC

**Đề bài:** Nhập `segment`/`base`/`limit` và `logical address`; dịch địa chỉ, phát hiện *segmentation fault* và minh họa bảo vệ vùng nhớ.

| Thông tin | Nội dung |
|---|---|
| **Mã đề tài** | `OS_MEM_12` |
| **Học phần / Lớp** | Hệ điều hành (*Operating Systems*) — `[ĐIỀN MÃ LỚP]` |
| **Giảng viên hướng dẫn** | `[ĐIỀN TÊN GIẢNG VIÊN]` |
| **Học kỳ / Năm học** | `[ĐIỀN HỌC KỲ / NĂM HỌC]` |
| **Nhóm thực hiện** | `[ĐIỀN TÊN NHÓM]` |
| **Repository Git** | https://github.com/lat71920-sudo/project-alpha |
| **Video demo công khai** | `[ĐIỀN LINK VIDEO DEMO CÔNG KHAI]` |

### Danh sách thành viên và vai trò

| STT | Họ và tên | MSSV | Vai trò chính |
|---:|---|---|---|
| 1 | `[ĐIỀN HỌ TÊN TV1]` | `[ĐIỀN MSSV]` | Nhóm trưởng, thiết kế lõi thuật toán (`segmentation_core.py`) |
| 2 | `[ĐIỀN HỌ TÊN TV2]` | `[ĐIỀN MSSV]` | Xây dựng CSV I/O, CLI và dữ liệu kiểm thử (`csv_io.py`, `cli.py`, `input/`) |
| 3 | `[ĐIỀN HỌ TÊN TV3]` | `[ĐIỀN MSSV]` | Phát triển REST API & Web GUI trực quan (`server.py`, `src/web/`) |
| 4 | `[ĐIỀN HỌ TÊN TV4]` | `[ĐIỀN MSSV]` | Kiểm thử Oracle, benchmark hiệu năng và tổng hợp báo cáo (`tests/`, `scripts/`, `docs/`) |

*(Nếu nhóm ít hơn 4 thành viên, gộp các vai trò tương ứng và cập nhật lại bảng trước khi nộp.)*

---

## TÓM TẮT (ABSTRACT)

Đồ án `OS_MEM_12` xây dựng bộ mô phỏng phân đoạn bộ nhớ (*Segmentation*) và dịch địa chỉ logic (*logical address translation*) thuần thư viện chuẩn Python 3.12 kèm giao diện web trực quan. Hệ thống nhập bảng phân đoạn gồm `segment_id`, `base`, `limit`, quyền (`R/W/X`), bit hợp lệ (`valid`) và đặc quyền (`USER/KERNEL`), đồng thời dịch từng địa chỉ hoặc hàng loạt từ CSV. Lõi thuật toán triển khai 8 bước kiểm tra tất định (*fail-closed*), phát hiện lỗi biên (*off-by-one*), vi phạm quyền, vi phạm đặc quyền, chồng lấn vùng nhớ (*overlap*) và đo phân mảnh ngoài (*external fragmentation*). Toàn bộ 12 ca kiểm thử tự động — gồm oracle tính tay và 500 truy vấn ngẫu nhiên — đều đạt 100% trong 0,597 giây. Benchmark với 1.000 segment và 10.000 truy vấn cho thấy tra cứu `dict` (`O(1)`) đạt 66.182 req/s, nhanh gấp 2,11 lần quét tuyến tính (`O(S)`). Mã nguồn, CSV mẫu, báo cáo test và hướng dẫn chạy sạch đều sẵn sàng trên repository.

---

## BẢNG ÁNH XẠ NHANH CÂU HỎI PHẢN BIỆN (Q1–Q6)

| Câu hỏi | Trọng tâm | Mục tương ứng | Bằng chứng trong repository |
|---|---|---|---|
| **Q1** | Bài toán, mô hình, giả định, I/O, phân biệt mô phỏng/hiện thực | Mục 1 | `input/segments_normal.csv`, `input/segments_overlap_fault.csv` |
| **Q2** | Pseudocode, flowchart, invariant, trace thủ công từng bước | Mục 2 | `src/segmentation_core.py` (`translate_address`, `detect_overlaps`) |
| **Q3** | Bằng chứng đúng: oracle, test thường/biên/lỗi dễ sai, phân tích sai khác | Mục 4 | `tests/test_oracle.py`, `output/test_report.txt`, `output/trace_*.csv` |
| **Q4** | Kiến trúc module, CSV I/O, CLI, Web GUI, bản đồ bộ nhớ | Mục 3 | `README.md`, `src/csv_io.py`, `src/cli.py`, `src/server.py`, `src/web/` |
| **Q5** | Chỉ số đánh giá, công thức, độ phức tạp, benchmark & trade-off | Mục 5 | `scripts/benchmark.py`, `output/benchmark_results.csv` |
| **Q6** | Kế hoạch 8 tuần, commit/issue, đóng góp, rủi ro & cải tiến | Mục 6 & 7 | `git log`, `.github/workflows/ci.yml`, bảng phân công Mục 6 |

---

## 1. BỐI CẢNH VÀ MÔ HÌNH (Q1)

### 1.1. Đặt bài toán và lý do chọn đề tài

Trong các hệ điều hành (*Operating Systems*), góc nhìn bộ nhớ của lập trình viên không phải là một mảng byte tuyến tính mà là tập các khối logic độc lập như mã lệnh (*code/text*), dữ liệu tĩnh (*data*), vùng cấp phát động (*heap*), ngăn xếp (*stack*) và thư viện chia sẻ (*shared library*). Kỹ thuật **phân đoạn (*Segmentation*)** ánh xạ trực tiếp góc nhìn logic này sang bộ nhớ vật lý (*physical memory*) bằng cách biểu diễn mỗi địa chỉ logic (*logical address*) dưới dạng cặp `<segment_id, offset>` (`<s, d>`).

Khi chương trình chạy thật, phần cứng quản lý bộ nhớ (*MMU — Memory Management Unit*) thực hiện kiểm tra biên và quyền bảo vệ ở cấp phần cứng; người học thường chỉ thấy thông báo `Segmentation fault (core dumped)` mà không quan sát được bước kiểm tra nào đã thất bại. Đề tài `OS_MEM_12` giải quyết vấn đề đó bằng cách **mô hình hóa tường minh từng bước dịch địa chỉ**, giúp người học hiểu rõ mối liên hệ giữa thanh ghi bảng phân đoạn (`STBR` — *Segment Table Base Register*, `STLR` — *Segment Table Length Register*), kiểm tra biên nửa mở `[0, limit)`, quyền `R/W/X`, đặc quyền `USER/KERNEL` và hiện tượng phân mảnh ngoài (*external fragmentation*).

### 1.2. Thuật ngữ kỹ thuật

| Thuật ngữ tiếng Việt | Tiếng Anh | Ý nghĩa trong đề tài |
|---|---|---|
| Phân đoạn bộ nhớ | *Segmentation* | Chia không gian địa chỉ tiến trình thành các segment có độ dài thay đổi |
| Địa chỉ logic | *Logical Address* | Cặp `<s, d>` gồm số hiệu segment `s` và độ lệch (*offset*) `d` |
| Địa chỉ vật lý | *Physical Address (PA)* | Địa chỉ byte thực trên RAM, tính bằng `base[s] + d` |
| Bảng phân đoạn | *Segment Table* | Mảng/bảng ánh xạ `s → (base, limit, permissions, valid, privilege)` |
| Thanh ghi cơ sở / độ dài bảng | *STBR / STLR* | Điểm bắt đầu và số lượng mục (*descriptor*) trong bảng segment |
| Lỗi phân đoạn | *Segmentation Fault* | Ngắt phần mềm (*trap*) khi địa chỉ logic sai, thiếu segment hoặc vượt `limit` |
| Lỗi bảo vệ vùng nhớ | *Protection Fault* | Vi phạm mặt nạ quyền đọc/ghi/thực thi (`R/W/X`) hoặc vòng đặc quyền (*privilege ring*) |
| Phân mảnh ngoài | *External Fragmentation* | Bộ nhớ trống bị xé lẻ thành nhiều lỗ nhỏ không liền kề |
| Chồng lấn vùng nhớ | *Memory Overlap* | Lỗi cấu hình khi hai segment hợp lệ cùng chiếm chung một dải byte vật lý |

### 1.3. Sơ đồ mô hình tổng quát

```mermaid
flowchart LR
    CPU["CPU sinh địa chỉ logic<br/>&lt;s, d&gt;, access (R/W/X), ring"] --> ST["Bảng Segment<br/>(STBR / STLR)"]
    ST -->|"valid, privilege,<br/>base, limit, perm"| CHK{"MMU Pipeline<br/>8 bước kiểm tra"}
    CHK -->|"Đạt mọi điều kiện"| RAM["RAM vật lý<br/>PA = base + d<br/>(0 <= PA < RAM_SIZE)"]
    CHK -->|"Vi phạm bất kỳ bước nào"| TRAP["Trap về OS<br/>FAULT + mã lỗi<br/>PA = None (fail-closed)"]
```

*Hình 1.1: Mô hình dịch địa chỉ và bảo vệ vùng nhớ bằng Segmentation (liên hệ trực tiếp với tiến trình / Process Address Space).*

### 1.4. Đặc tả đầu vào, đầu ra và giả định

**Đầu vào (*Input*):**
1. **Bảng phân đoạn** (`segments_*.csv` hoặc chỉnh sửa trên Web GUI), mỗi dòng đại diện một *segment descriptor*:
   - `segment_id` (số nguyên `≥ 0`, duy nhất), `name` (tên vùng nhớ),
   - `base` (địa chỉ vật lý bắt đầu, `≥ 0`), `limit` (kích thước theo byte, `≥ 0`),
   - `permissions` (chuỗi mặt nạ gồm `R`, `W`, `X`, `-`),
   - `valid` (`1` = đang hợp lệ / hiện diện trong RAM, `0` = không hợp lệ / đã bị *swap out*),
   - `privilege` (`USER` ≈ Ring 3 hoặc `KERNEL` ≈ Ring 0).
2. **Dung lượng bộ nhớ vật lý** `physical_memory_size` (mặc định `8192` bytes).
3. **Địa chỉ logic / danh sách truy vấn** (`requests_*.csv` hoặc nhập trực tiếp): `segment_id`, `offset` (hỗ trợ thập phân và hệ 16 dạng `0x...`), `access_mode` (`R`/`W`/`X`), `caller_mode` (`USER`/`KERNEL`).

**Đầu ra (*Output*):**
- Trạng thái `OK` hoặc `FAULT`, mã lỗi chuẩn hóa (`FaultCode`), địa chỉ vật lý dạng thập phân và hệ 16 (nếu `OK`), hoặc `None` (nếu `FAULT`).
- Chuỗi *trace* tối đa 8 bước ghi rõ bước nào `PASS`, bước nào `FAIL` kèm giải thích tiếng Việt.
- Bản đồ bộ nhớ vật lý (SVG trên Web GUI và ASCII trên CLI) cùng chỉ số phân mảnh ngoài, danh sách khoảng trống (*free holes*), vùng chồng lấn (*overlap*) và segment vượt biên RAM.

**Các giả định mô hình hóa:**
- Mỗi bộ dữ liệu biểu diễn ảnh chụp (*snapshot*) không gian địa chỉ của một tiến trình tại một thời điểm (kèm một segment mô phỏng vùng nhớ `KERNEL_DATA` ở Ring 0 để minh họa bảo vệ đặc quyền).
- Mọi segment hợp lệ tăng dần từ `base` đến `base + limit - 1`; phạm vi offset hợp lệ luôn là nửa mở `[0, limit)`.
- Không gian byte được đánh chỉ số từ `0` đến `physical_memory_size - 1`.
- Nếu `limit = 0` (segment rỗng), không tồn tại offset nào hợp lệ (kể cả `offset = 0`).

### 1.5. Phân biệt mô phỏng với hiện thực và giới hạn 8 tuần

| Khía cạnh | Hệ điều hành thực tế (x86/Linux) | Mô phỏng trong `OS_MEM_12` |
|---|---|---|
| Dịch địa chỉ | Thực hiện bởi mạch phần cứng MMU + bộ đệm *segment descriptor cache* trong 1 chu kỳ | Thực hiện bằng hàm thuần Python `translate_address()` kèm ghi trace |
| Xử lý lỗi (*trap*) | CPU chuyển sang *interrupt handler* của nhân, gửi tín hiệu `SIGSEGV` kết thúc/xử lý tiến trình | Trả về `TranslationResult(status="FAULT", fault_code=..., physical_address=None)` để người học quan sát |
| Phân mảnh & cấp phát | Nhân OS dùng *buddy allocator*, *slab*, hoặc phân trang kết hợp phân đoạn (*paged segmentation*) | Chỉ nạp/kiểm tra bảng segment tĩnh và tính thống kê phân mảnh ngoài; không tự nén (*compaction*) |
| Bảo vệ đặc quyền | 4 vòng Ring (x86) + bit DPL/CPL/RPL + kiểm tra đa tầng | Đơn giản hóa thành 2 mức `USER` (Ring 3) và `KERNEL` (Ring 0) |

**Giới hạn chủ động không làm trong 8 tuần:**
- Không kết hợp phân trang (*segmentation with paging* / Intel IA-32 multi-level page table).
- Không cài đặt thuật toán cấp phát động (First-Fit/Best-Fit/Worst-Fit) hay chống phân mảnh (*compaction*).
- Không mô phỏng *copy-on-write*, *stack growth* tự động hướng xuống (`expand-down` segment), hoặc đa luồng cạnh tranh sửa bảng segment đồng thời.

---

## 2. THUẬT TOÁN VÀ CƠ CHẾ (Q2)

### 2.1. Cấu trúc dữ liệu

Mọi cấu trúc dữ liệu trong [segmentation_core.py](file:///home/antigravity/lat71920-sudo/project-alpha/src/segmentation_core.py) đều dùng `dataclass(frozen=True)` (bất biến — *immutable*) để tránh tác dụng phụ:

- **`SegmentEntry`**: `(segment_id, name, base, limit, permissions, valid, privilege)`. Thuộc tính dẫn xuất: `end = base + limit`, `last_valid_physical = base + limit - 1` (hoặc `None` nếu `limit == 0`).
- **`SegmentTable`**: lưu song song `_entries_list` (sắp xếp theo `segment_id`, phục vụ tra cứu tuyến tính `O(S)` và biểu diễn chuẩn `STLR`) và `_entries_dict` (bảng băm phục vụ tra cứu `O(1)` trung bình). Khi khởi tạo sẽ chạy `detect_overlaps()` và kiểm tra segment vượt RAM; nếu `strict=True`, mọi vi phạm đều ném `SegmentTableError`.
- **`TraceStep`**: `(step, stage, passed, detail)`.
- **`TranslationResult`**: lưu toàn bộ đầu vào đã chuẩn hóa, `status`, `fault_code`, `physical_address` (chỉ có giá trị khi `OK`), `candidate_address` (chỉ dùng vẽ điểm bị chặn trên bản đồ), và tuple `trace`.
- **`MemoryAnalysis`**: lưu tổng byte đã cấp phát hợp nhất (`total_allocated_bytes`), tổng byte trống (`total_free_bytes`), số lỗ trống, lỗ trống lớn nhất, tỉ lệ phân mảnh ngoài `external_fragmentation_ratio`, danh sách `overlaps`, `out_of_ram_segments`, `merged_intervals` và `free_intervals`.

### 2.2. Mã giả (Pseudocode) thuật toán dịch địa chỉ 8 bước

```text
ALGORITHM TRANSLATE_ADDRESS(table, raw_s, raw_d, raw_access, raw_caller, strategy):
  // Bước 1: Kiểm tra cú pháp và miền giá trị (chặn sớm chuỗi lỗi & số âm)
  access ← parse_access_mode(raw_access)        // ∈ {R, W, X}
  caller ← parse_privilege(raw_caller)          // ∈ {USER, KERNEL}
  s ← parse_int_flexible(raw_s)                 // hỗ trợ decimal và hex 0x...
  d ← parse_int_flexible(raw_d)
  IF lỗi cú pháp OR s < 0 OR d < 0 THEN
      RETURN FAULT(INVALID_ADDRESS_FORMAT, PA = None)

  // Bước 2: Tra cứu bảng segment (tương đương STBR + s < STLR)
  entry ← table.lookup(s, strategy)             // dict: O(1) | linear: O(S)
  IF entry == NULL THEN
      RETURN FAULT(SEGMENT_NOT_FOUND, PA = None)

  // Bước 3: Kiểm tra bit hợp lệ (valid / present bit)
  IF entry.valid == FALSE THEN
      RETURN FAULT(SEGMENT_INVALID, PA = None)

  // Bước 4: Kiểm tra đặc quyền CPU (USER không truy cập KERNEL)
  IF caller == USER AND entry.privilege == KERNEL THEN
      RETURN FAULT(PRIVILEGE_VIOLATION, PA = None)

  // Bước 5: Kiểm tra giới hạn nghiêm ngặt (0 <= d < limit)
  // Bắt cả trường hợp đặc biệt limit == 0 và lỗi off-by-one (d == limit)
  IF entry.limit == 0 OR d >= entry.limit THEN
      RETURN FAULT(SEGMENT_FAULT_BOUNDS, PA = None)

  // Bước 6: Kiểm tra mặt nạ quyền bảo vệ (R/W/X)
  IF access NOT IN entry.permissions THEN
      RETURN FAULT(PROTECTION_FAULT, PA = None)

  // Bước 7: Cộng địa chỉ vật lý
  PA ← entry.base + d

  // Bước 8: Kiểm tra biên trên RAM vật lý
  IF PA >= table.physical_memory_size THEN
      RETURN FAULT(PHYSICAL_OUT_OF_BOUNDS, PA = None)

  RETURN OK(PA)
```

### 2.3. Lưu đồ trạng thái kiểm tra (Flowchart)

```mermaid
flowchart TD
    S(["Bắt đầu: <s, d>, access, caller"]) --> B1{"B1: Hợp lệ định dạng<br/>& s >= 0, d >= 0?"}
    B1 -- Sai --> F1["INVALID_ADDRESS_FORMAT"]
    B1 -- Đúng --> B2{"B2: Tồn tại segment s?"}
    B2 -- Không --> F2["SEGMENT_NOT_FOUND"]
    B2 -- Có --> B3{"B3: valid == 1?"}
    B3 -- Sai --> F3["SEGMENT_INVALID"]
    B3 -- Đúng --> B4{"B4: Đủ đặc quyền<br/>(USER ↛ KERNEL)?"}
    B4 -- Sai --> F4["PRIVILEGE_VIOLATION"]
    B4 -- Đúng --> B5{"B5: limit > 0 và<br/>d < limit?"}
    B5 -- Sai --> F5["SEGMENT_FAULT_BOUNDS"]
    B5 -- Đúng --> B6{"B6: access ∈ permissions?"}
    B6 -- Sai --> F6["PROTECTION_FAULT"]
    B6 -- Đúng --> B7["B7: PA = base + d"]
    B7 --> B8{"B8: PA < RAM_SIZE?"}
    B8 -- Sai --> F8["PHYSICAL_OUT_OF_BOUNDS"]
    B8 -- Đúng --> OK(["OK: Trả về PA (Dec/Hex)"])
```

*Hình 2.1: Lưu đồ chuỗi kiểm tra 8 bước tất định của MMU trong `OS_MEM_12`.*

### 2.4. Bất biến (Invariants) và chính sách ưu tiên (Tie-breaking)

1. **Nguyên tắc an toàn *fail-closed*:** Mọi kết quả có `status == "FAULT"` **luôn** thỏa `physical_address is None`. Trường `candidate_address` chỉ dùng để trực quan hóa vị trí bị chặn trên bản đồ bộ nhớ, không bao giờ được coi là địa chỉ hợp lệ.
2. **Thứ tự ưu tiên lỗi khi nhiều vi phạm xảy ra cùng lúc:** Hệ thống kiểm tra theo thứ tự bảo mật tăng dần: *Định dạng* → *Tồn tại* → *Hợp lệ (`valid`)* → *Đặc quyền (`USER/KERNEL`)* → *Biên (`limit`)* → *Quyền (`R/W/X`)* → *Biên RAM vật lý*. Ví dụ: tiến trình `USER` đọc `KERNEL_DATA` với `offset` vượt biên và quyền sai sẽ luôn nhận `PRIVILEGE_VIOLATION` thay vì `SEGMENT_FAULT_BOUNDS`, tránh rò rỉ kích thước (*limit*) của vùng nhớ nhân.
3. **Biên nửa mở không chồng lấn:** Segment `S` chiếm `[base, base + limit)`. Hai segment liền kề `HEAP = [3200, 4300)` và `STACK = [4300, 4700)` **không** chồng lấn vì `4300 >= 4300`.
4. **Phân vùng RAM:** `total_allocated_bytes + total_free_bytes == physical_memory_size` luôn đúng ngay cả khi có segment chồng lấn (nhờ hợp nhất khoảng trước khi cộng) hoặc vượt RAM (nhờ cắt khoảng `[0, RAM_SIZE)` khi thống kê, vẫn giữ nguyên cảnh báo trong `out_of_ram_segments`).
5. **Thứ tự xác định (*deterministic tie-breaking*) khi phát hiện overlap:** Các segment hợp lệ có `limit > 0` được sắp theo khóa `(base, segment_id)`; các cặp overlap được chuẩn hóa `(min(id_a, id_b), max(id_a, id_b))` và sắp theo `(overlap_start, segment_a, segment_b)` nên kết quả không đổi bất kể thứ tự dòng trong file CSV.

### 2.5. Thuật toán phát hiện chồng lấn và tính phân mảnh

```text
ALGORITHM DETECT_OVERLAPS(entries):
  active ← sort([e ∈ entries : e.valid AND e.limit > 0], key=(e.base, e.segment_id))
  overlaps ← []
  FOR i ← 0 .. len(active) - 1:
      a ← active[i]
      FOR j ← i + 1 .. len(active) - 1:
          b ← active[j]
          IF b.base >= a.end THEN BREAK        // các phần tử sau đều có base >= b.base
          ov_start ← max(a.base, b.base)
          ov_end   ← min(a.end, b.end)
          IF ov_start < ov_end THEN
              overlaps.append(pair_ordered(a, b, ov_start, ov_end))
  RETURN sort(overlaps, key=(ov_start, seg_a, seg_b))
```

Độ phức tạp thời gian: `O(S log S + K)` với `S` là số segment hợp lệ và `K` là số cặp chồng lấn thực tế (thực tế thường `K = 0`, nên gần như tuyến tính sau bước sắp xếp).

### 2.6. Trace thủ công trên bộ dữ liệu nhỏ

Với `RAM = 8192` bytes và bảng `input/segments_normal.csv`:
- `S0 (CODE)`: `base=1400`, `limit=1000`, `perm=R-X`, `valid=1`, `priv=USER`
- `S3 (HEAP)`: `base=3200`, `limit=1100`, `perm=RW-`, `valid=1`, `priv=USER`
- `S5 (KERNEL_DATA)`: `base=0`, `limit=1024`, `perm=RW-`, `valid=1`, `priv=KERNEL`

| Truy vấn | B1 Format | B2 Lookup | B3 Valid | B4 Priv | B5 Bounds | B6 Perm | B7 Add | B8 RAM | Kết luận |
|---|---|---|---|---|---|---|---|---|---|
| `<0, 219>, X, USER` | PASS | S0 | PASS (1) | PASS | `219 < 1000` PASS | `X ∈ R-X` PASS | `1400+219=1619` | `1619<8192` PASS | **OK**, PA = `1619 (0x653)` |
| `<0, 1000>, R, USER` | PASS | S0 | PASS (1) | PASS | `1000 < 1000` **FAIL** | *(dừng)* | — | — | **FAULT** (`SEGMENT_FAULT_BOUNDS`, *off-by-one*) |
| `<0, 100>, W, USER` | PASS | S0 | PASS (1) | PASS | `100 < 1000` PASS | `W ∈ R-X` **FAIL** | — | — | **FAULT** (`PROTECTION_FAULT`) |
| `<5, 0>, R, USER` | PASS | S5 | PASS (1) | **FAIL** (`USER→KERNEL`) | *(dừng)* | — | — | — | **FAULT** (`PRIVILEGE_VIOLATION`) |
| `<3, 1099>, W, USER` | PASS | S3 | PASS (1) | PASS | `1099 < 1100` PASS | `W ∈ RW-` PASS | `3200+1099=4299` | `4299<8192` PASS | **OK**, PA = `4299 (0x10CB)` |

---

## 3. KIẾN TRÚC VÀ CÀI ĐẶT (Q4)

### 3.1. Kiến trúc phân tầng (Module Diagram)

Hệ thống tách bạch rõ ràng giữa **thuật toán lõi**, **tầng dữ liệu CSV**, **tầng dịch vụ HTTP/CLI** và **giao diện người dùng**, đảm bảo không giấu logic trong GUI:

```mermaid
flowchart TB
    subgraph UI["Tầng giao diện"]
        CLI["src/cli.py<br/>(CLI + ASCII Map)"]
        WEB["src/web/<br/>index.html, styles.css, app.js"]
    end
    subgraph SVC["Tầng dịch vụ / API"]
        SRV["src/server.py<br/>ThreadingHTTPServer + REST JSON"]
    end
    subgraph IO["Tầng dữ liệu"]
        CSV["src/csv_io.py<br/>Parse & Serialize RFC 4180"]
        DATA["input/*.csv & output/*.csv"]
    end
    subgraph CORE["Tầng thuật toán lõi (thuần Python)"]
        ENG["src/segmentation_core.py<br/>SegmentTable, translate_address,<br/>detect_overlaps, analyze_memory_map"]
    end

    WEB -->|"HTTP JSON /api/*"| SRV
    SRV --> CSV
    SRV --> ENG
    CLI --> CSV
    CLI --> ENG
    CSV <--> DATA
    CSV --> ENG
```

*Hình 3.1: Kiến trúc phân tầng của `OS_MEM_12` — lõi `segmentation_core.py` hoàn toàn độc lập với I/O và GUI.*

### 3.2. Vai trò từng module và xử lý lỗi

- **`src/segmentation_core.py`**: Cài đặt toàn bộ mô hình, quy tắc chuẩn hóa `normalize_permissions()`, hàm `parse_int_flexible()` (từ chối rõ boolean, float, chuỗi rỗng, hỗ trợ hex `0x...`), `SegmentTable`, `detect_overlaps()`, `analyze_memory_map()`, `translate_address()` và `translate_batch()`.
- **`src/csv_io.py`**: Kiểm tra thiếu cột bắt buộc, loại bỏ UTF-8 BOM, bỏ qua dòng trống. Riêng `parse_requests_csv_text()` cố tình giữ nguyên chuỗi thô ở `segment_id`/`offset` để các ca lỗi định dạng (như `"abc"` hoặc `"-2"`) đi qua pipeline và được ghi nhận thành `INVALID_ADDRESS_FORMAT` trong báo cáo thay vì làm sập cả lô chạy.
- **`src/cli.py`**: Hỗ trợ 3 lệnh con `translate`, `batch`, `map` (cùng cờ `--strict`, `--strategy dict|linear`, `--json`, `--output`).
- **`src/server.py`**: Máy chủ HTTP đa luồng thuần thư viện chuẩn (`ThreadingHTTPServer`) cung cấp các endpoint:
  - `GET /api/health`, `GET /api/presets`, `GET /api/presets/<id>`
  - `POST /api/analyze`, `POST /api/translate`, `POST /api/batch`, `POST /api/export-csv`
  - Giới hạn kích thước JSON payload 5 MB và chặn path traversal khi phục vụ file tĩnh.
- **`src/web/`**: Giao diện web tiếng Việt tương tác gồm 5 thẻ KPI bộ nhớ, form dịch đơn lẻ kèm 6 nút thử nhanh, bản đồ RAM vật lý SVG (có tooltip, vùng chồng lấn gạch chéo đỏ, đánh dấu `PA` hợp lệ xanh hoặc điểm bị chặn đỏ nét đứt), danh sách pipeline 8 bước, và 3 tab (Batch CSV, Bảng Segment CRUD, Tham chiếu thuật toán).

### 3.3. Cách chạy từ repository sạch

Không cần cài đặt thư viện ngoài (`pip install`):

```bash
git clone https://github.com/lat71920-sudo/project-alpha.git
cd project-alpha

# 1. Chạy bộ kiểm thử tự động & xuất report
python3 tests/run_tests.py

# 2. Chạy CLI batch & bản đồ ASCII
python3 -m src.cli batch --segments input/segments_normal.csv \
  --requests input/requests_demo_all.csv --output output/trace_demo_all.csv
python3 -m src.cli map --segments input/segments_normal.csv --ram-size 8192

# 3. Chạy Web GUI tại http://127.0.0.1:8000
python3 -m src.server --port 8000

# 4. Tái tạo toàn bộ output/ và chạy benchmark
python3 scripts/generate_outputs.py
python3 scripts/benchmark.py
```

### 3.4. Ví dụ CSV đầu vào và đầu ra

Trích `input/segments_normal.csv`:
```csv
segment_id,name,base,limit,permissions,valid,privilege
0,CODE,1400,1000,R-X,1,USER
1,DATA,6300,400,RW-,1,USER
2,STACK,4300,400,RW-,1,USER
3,HEAP,3200,1100,RW-,1,USER
4,SHARED_RO,4700,1000,R--,1,USER
5,KERNEL_DATA,0,1024,RW-,1,KERNEL
6,SWAPPED_OUT,7200,500,RW-,0,USER
7,EMPTY_SEG,7800,0,RW-,1,USER
```

Trích `output/trace_demo_all.csv`:
```csv
request_id,segment_id,offset,access_mode,caller_mode,status,fault_code,segment_name,base,limit,permissions,physical_address,physical_address_hex,message
D01,0,219,X,USER,OK,OK,CODE,1400,1000,R-X,1619,0x653,"Dịch thành công: <0, 219> (X) -> PA=1619 (0x653) trong CODE."
D04,0,1000,R,USER,FAULT,SEGMENT_FAULT_BOUNDS,CODE,1400,1000,R-X,,,Segmentation Fault (Bounds): Lỗi biên off-by-one: offset=1000 == limit=1000 (vùng hợp lệ là 0..999).
D05,0,100,W,USER,FAULT,PROTECTION_FAULT,CODE,1400,1000,R-X,,,"Protection Fault: Segment 0 (CODE) có quyền R-X, không cho phép thao tác WRITE (Ghi)."
D08,5,0,R,USER,FAULT,PRIVILEGE_VIOLATION,KERNEL_DATA,0,1024,RW-,,,Privilege Violation: Tiến trình USER không được phép truy cập Segment 5 (KERNEL_DATA) có đặc quyền KERNEL.
D09,5,0,R,KERNEL,OK,OK,KERNEL_DATA,0,1024,RW-,0,0x0,"Dịch thành công: <5, 0> (R) -> PA=0 (0x0) trong KERNEL_DATA."
```

---

## 4. KIỂM CHỨNG VÀ TRỰC QUAN HÓA (Q3)

### 4.1. Thiết kế Test Oracle độc lập

Trong [tests/test_oracle.py](file:///home/antigravity/lat71920-sudo/project-alpha/tests/test_oracle.py), nhóm xây dựng hàm `hand_oracle_translate()` độc lập hoàn toàn với `SegmentTable`, `csv_io` và giao diện web để đối chiếu kết quả:
- **12 test cases tự động** (`python3 tests/run_tests.py`) chạy đạt **12/12 OK** trong **0.597 giây** (`output/test_report.txt`).
- Ngoài các bộ CSV đại diện (`normal`, `boundary`, `protection`), test `test_randomized_equivalence_oracle_dict_vs_linear` sinh tất định **500 truy vấn ngẫu nhiên** (`seed = 202612`) bao phủ cả số âm, biên `limit - 1`, `limit`, segment thiếu/invalid/empty, quyền `R/W/X`, `USER/KERNEL`, và kiểm chứng **đồng nhất 100%** giữa `oracle`, chiến lược `dict` và chiến lược `linear`.

### 4.2. Bảng đối chiếu Expected / Actual trên các ca đại diện

| Nhóm kiểm thử | Mã | Đầu vào `<s, d>, acc, ring` | Expected (Oracle) | Actual (`trace_*.csv`) | Đánh giá |
|---|---|---|---|---|---|
| **Thường (Normal)** | `N02` | `<0, 219>, R, USER` | `OK`, `PA = 1619` (`1400+219`) | `OK`, `PA = 1619 (0x653)` | PASS |
| **Thường (Hex)** | `N08` | `<0, 0x100>, X, USER` | `OK`, `PA = 1656` (`1400+256`) | `OK`, `PA = 1656 (0x678)` | PASS |
| **Thường (Kernel)** | `N07` | `<5, 64>, W, KERNEL` | `OK`, `PA = 64` | `OK`, `PA = 64 (0x40)` | PASS |
| **Biên dưới** | `B01` | `<0, 0>, R, USER` | `OK`, `PA = 1400` | `OK`, `PA = 1400 (0x578)` | PASS |
| **Biên trên hợp lệ** | `B02` | `<0, 999>, X, USER` | `OK`, `PA = 2399` | `OK`, `PA = 2399 (0x95F)` | PASS |
| **Biên off-by-one** | `B03` | `<0, 1000>, R, USER` | `SEGMENT_FAULT_BOUNDS`, `None` | `SEGMENT_FAULT_BOUNDS`, `None` | PASS |
| **Liền kề HEAP→STACK** | `B06` | `<3, 1099>, W, USER` | `OK`, `PA = 4299` | `OK`, `PA = 4299 (0x10CB)` | PASS |
| **Liền kề tràn biên** | `B07` | `<3, 1100>, W, USER` | `SEGMENT_FAULT_BOUNDS`, `None` | `SEGMENT_FAULT_BOUNDS`, `None` | PASS |
| **Segment rỗng** | `B08` | `<7, 0>, R, USER` | `SEGMENT_FAULT_BOUNDS`, `None` | `SEGMENT_FAULT_BOUNDS`, `None` | PASS |
| **Offset âm** | `B09` | `<2, -1>, R, USER` | `INVALID_ADDRESS_FORMAT`, `None` | `INVALID_ADDRESS_FORMAT`, `None` | PASS |
| **Dễ sai (Ghi CODE)** | `P01` | `<0, 100>, W, USER` | `PROTECTION_FAULT`, `None` | `PROTECTION_FAULT`, `None` | PASS |
| **Dễ sai (Thực thi DATA)** | `P02` | `<1, 50>, X, USER` | `PROTECTION_FAULT`, `None` | `PROTECTION_FAULT`, `None` | PASS |
| **Dễ sai (USER→KERNEL)** | `P05` | `<5, 16>, R, USER` | `PRIVILEGE_VIOLATION`, `None` | `PRIVILEGE_VIOLATION`, `None` | PASS |
| **Dễ sai (valid=0)** | `P06` | `<6, 10>, R, USER` | `SEGMENT_INVALID`, `None` | `SEGMENT_INVALID`, `None` | PASS |
| **Thiếu segment** | `P07` | `<9, 0>, R, USER` | `SEGMENT_NOT_FOUND`, `None` | `SEGMENT_NOT_FOUND`, `None` | PASS |
| **Sai định dạng** | `P09` | `<0, abc>, R, USER` | `INVALID_ADDRESS_FORMAT`, `None` | `INVALID_ADDRESS_FORMAT`, `None` | PASS |
| **Vượt RAM vật lý** | Test | `S0[7900,600], d=292` | `PHYSICAL_OUT_OF_BOUNDS`, `None` | `PHYSICAL_OUT_OF_BOUNDS`, `None` | PASS |

### 4.3. Trực quan hóa bản đồ bộ nhớ vật lý

Kết quả xuất thực tế từ `python3 -m src.cli map --segments input/segments_normal.csv --ram-size 8192` (`output/memory_map_normal.txt`):

```text
=== BẢN ĐỒ BỘ NHỚ VẬT LÝ (RAM = 8192 bytes, STLR = 8) ===
Đã cấp phát (merged): 4924 B (60.1%) | Trống: 3268 B | Số lỗ trống: 4 | Phân mảnh ngoài: 54.3%

[    0 ..  1023] (1024 B) ███████                      S5
[ 1024 ..  1399] ( 376 B) ░░░                          FREE HOLE
[ 1400 ..  2399] (1000 B) ███████                      S0
[ 2400 ..  3199] ( 800 B) ░░░░░                        FREE HOLE
[ 3200 ..  5699] (2500 B) █████████████████            S3+S2+S4
[ 5700 ..  6299] ( 600 B) ░░░░                         FREE HOLE
[ 6300 ..  6699] ( 400 B) ███                          S1
[ 6700 ..  8191] (1492 B) ░░░░░░░░░░                   FREE HOLE
```

*Hình 4.1: Bản đồ bộ nhớ ASCII trên tập `segments_normal.csv` — không có overlap; `S3`, `S2`, `S4` nằm liền kề tại `[3200, 5700)`.*

Khi chạy với bảng cấu hình lỗi `input/segments_overlap_fault.csv` (`output/memory_map_overlap.txt`):

```text
=== BẢN ĐỒ BỘ NHỚ VẬT LÝ (RAM = 8192 bytes, STLR = 5) ===
Đã cấp phát (merged): 2692 B (32.9%) | Trống: 5500 B | Số lỗ trống: 3 | Phân mảnh ngoài: 56.4%
[CẢNH BÁO] Phát hiện 2 vùng chồng lấn:
  - S0 (CODE) & S1 (DATA_OVERLAP): [1800, 2400) (600 B)
  - S2 (STACK) & S3 (HEAP): [4600, 4700) (100 B)
[CẢNH BÁO] Segment vượt biên RAM: [9]
```

*Hình 4.2: Phát hiện chính xác 2 cặp overlap (`600 B` và `100 B`) và segment `S9` vượt RAM `8192` bytes.*

Trên Web GUI, bản đồ SVG hiển thị riêng từng segment theo màu, phân biệt lỗ trống, tô sọc chéo đỏ cho vùng overlap, đồng thời cắm chốt xanh `PA = 1,619 (0x653)` khi hợp lệ hoặc chốt đỏ nét đứt `BỊ CHẶN` khi xảy ra fault.

### 4.4. Phân tích sai khác và lỗi thực tế đã phát hiện

Trong quá trình rà soát đầu ra thực tế, nhóm phát hiện **một lỗi logic thật** trong hàm `analyze_memory_map()`:
- **Hiện tượng:** Ở phiên bản đầu, khi hợp nhất các segment liền kề `S3 [3200, 4300)`, `S2 [4300, 4700)` và `S4 [4700, 5700)` trong `segments_normal.csv`, code kiểm tra `kind = "overlap" if len(new_ids) > 1 else "allocated"`, khiến bản đồ ASCII vẽ ký hiệu chồng lấn `▓` dù `detect_overlaps()` báo đúng là **0 overlap**.
- **Nguyên nhân gốc:** Nhầm lẫn giữa **chạm biên liền kề** (`start == prev.end`) và **chồng lấn thực sự** (`start < prev.end`).
- **Cách khắc phục & hồi quy:** Sửa điều kiện thành `is_strict_overlap = start < prev.end or prev.kind == "overlap"` trong [segmentation_core.py](file:///home/antigravity/lat71920-sudo/project-alpha/src/segmentation_core.py) và bổ sung assertion hồi quy trong `test_normal_memory_partition_invariant` của [test_oracle.py](file:///home/antigravity/lat71920-sudo/project-alpha/tests/test_oracle.py).

Ngoài ra, qua kiểm tra trực quan giao diện Web GUI trên trình duyệt, nhóm đã sửa 3 lỗi nhỏ về UX: thêm inline SVG favicon (tránh lỗi 404 `/favicon.ico`), rút gọn nhãn `<select>` (`USER (R3)`, `X — Exec`) để không bị cắt chữ ở màn hình `1280px`, và tăng độ an toàn khi parse phản hồi lỗi HTTP trong `apiJson()`.

---

## 5. HIỆU NĂNG VÀ GIỚI HẠN (Q5)

### 5.1. Công thức chỉ số đánh giá

| Chỉ số | Công thức | Ý nghĩa |
|---|---|---|
| **Hiệu suất sử dụng RAM** | `Utilization = Total_Allocated_Bytes / RAM_Size` | Tỉ lệ bộ nhớ vật lý đang cấp phát hợp nhất |
| **Chỉ số phân mảnh ngoài** | `F_ext = 1 - (Largest_Free_Hole / Total_Free_Bytes)` (nếu `Total_Free_Bytes > 0`, ngược lại `0`) | Đo mức độ xé lẻ vùng trống (`0%`: 1 lỗ liên tục; tiến gần `100%`: rất rời rạc) |
| **Độ trễ trung bình** | `Latency = (median_ms × 1000) / N` (µs/truy vấn) | Thời gian dịch 1 địa chỉ logic ở lõi |
| **Thông lượng** | `Throughput = N / (median_ms / 1000)` (req/s) | Số lượt dịch địa chỉ xử lý mỗi giây |
| **Tỉ lệ lỗi** | `Fault_Rate = (Faults / N) × 100%` | Tỉ lệ truy vấn bị MMU chặn |

Với `segments_normal.csv`: `Total_Allocated = 4924 B` (`60.1%`), `Total_Free = 3268 B`, `Largest_Hole = 1492 B` (`[6700, 8192)`), suy ra `F_ext = 1 - 1492/3268 ≈ 54.35%`. Điều này minh họa đúng nhược điểm kinh điển của Segmentation: dù còn trống `3268 B`, hệ điều hành vẫn **không thể** cấp phát một segment mới lớn hơn `1492 B` nếu không thực hiện *compaction*.

### 5.2. Độ phức tạp thuật toán

| Thao tác | `dict` (hash table) | `linear` (quét tuần tự) | Bộ nhớ phụ |
|---|---|---|---|
| Xây dựng `SegmentTable` (`S` segment) | `O(S log S)` (sắp xếp + kiểm tra overlap) | `O(S log S)` | `O(S)` |
| Dịch 1 địa chỉ (không trace) | `O(1)` trung bình | `O(S)` | `O(1)` |
| Dịch `N` địa chỉ | `O(N)` trung bình | `O(N × S)` | `O(1)` (nếu không lưu lịch sử) |
| Phát hiện chồng lấn | `O(S log S + K)` | `O(S log S + K)` | `O(K)` |
| Phân tích bản đồ & phân mảnh | `O(S log S)` | `O(S log S)` | `O(S)` |

### 5.3. Phương pháp đo và kết quả Benchmark thực tế

Chạy `python3 scripts/benchmark.py` trên **Python 3.12.16 (Linux x86_64)** với `repeats = 3`, đo thời gian bằng `time.perf_counter_ns()` (lấy giá trị trung vị `median_ms`) và đo đỉnh bộ nhớ heap riêng bằng `tracemalloc` trên mẫu `min(N, 500)` để tránh chi phí hook cấp phát làm lệch số đo thời gian. Số liệu đầy đủ lưu tại [output/benchmark_results.csv](file:///home/antigravity/lat71920-sudo/project-alpha/output/benchmark_results.csv):

| S (Segments) | N (Requests) | Chiến lược | Median (ms) | Min / Max (ms) | µs / req | Throughput (req/s) | Peak Heap (KB) | Overlap Check (µs) |
|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 5 | 10,000 | `dict` | 153.55 | 152.90 / 163.76 | 15.355 | 65,125 | 5.4 | 32.32 |
| 5 | 10,000 | `linear` | 152.28 | 150.23 / 154.18 | 15.228 | 65,668 | 5.4 | 32.32 |
| 50 | 10,000 | `dict` | 152.02 | 151.95 / 152.11 | 15.202 | 65,779 | 5.4 | 66.77 |
| 50 | 10,000 | `linear` | 161.40 | 160.35 / 164.25 | 16.140 | 61,959 | 5.4 | 66.77 |
| 200 | 10,000 | `dict` | 147.93 | 147.50 / 149.95 | 14.793 | 67,599 | 5.4 | 153.05 |
| 200 | 10,000 | `linear` | 182.74 | 180.12 / 184.62 | 18.274 | 54,724 | 5.4 | 153.05 |
| 1,000 | 10,000 | `dict` | 151.10 | 150.77 / 152.17 | 15.110 | 66,182 | 5.4 | 804.88 |
| 1,000 | 10,000 | `linear` | 318.13 | 316.15 / 319.33 | 31.813 | 31,434 | 5.4 | 804.88 |
| 16 | 1,000 | `dict` | 14.79 | 14.76 / 15.20 | 14.794 | 67,594 | 5.4 | 30.33 |
| 16 | 1,000 | `linear` | 15.11 | 14.97 / 15.14 | 15.109 | 66,185 | 5.4 | 30.33 |
| 16 | 50,000 | `dict` | 768.21 | 753.55 / 768.31 | 15.364 | 65,086 | 5.6 | 38.55 |
| 16 | 50,000 | `linear` | 790.80 | 778.84 / 794.62 | 15.816 | 63,227 | 5.4 | 38.55 |
| 16 | 100,000 | `dict` | 1,514.59 | 1,514.15 / 1,516.14 | 15.146 | 66,024 | 5.6 | 45.24 |
| 16 | 100,000 | `linear` | 1,582.55 | 1,560.44 / 1,592.21 | 15.825 | 63,189 | 5.4 | 45.24 |

### 5.4. Phân tích Trade-off và hạn chế

1. **Khi bảng segment nhỏ (`S = 5..16`):** Chi phí tra cứu bị chi phối bởi overhead kiểm tra dữ liệu/khởi tạo đối tượng `TranslationResult` trong Python (~`15 µs/req`). Do đó `linear` gần như ngang bằng `dict` (`152.28 ms` so với `153.55 ms` ở `S=5`) và dùng ít cấu trúc phụ hơn (giống lý do CPU thật chỉ cần vài thanh ghi segment hoặc bảng ngắn trong bộ nhớ cache L1).
2. **Khi bảng segment lớn (`S ≥ 200`):** Chi phí quét tuyến tính lộ rõ. Ở `S = 1,000`, `dict` giữ nguyên `151.10 ms` (`66,182 req/s`), trong khi `linear` tăng lên `318.13 ms` (`31,434 req/s`) — **`dict` nhanh hơn 2,11 lần**.
3. **Ổn định bộ nhớ:** Đỉnh heap gần như hằng số (`5.4 – 5.6 KB`) khi `N` tăng từ `1,000` lên `100,000` vì `translate_address()` không lưu vết tích lũy khi `include_trace=False`.
4. **Trade-off an toàn vs hiệu năng (*safety vs overhead*):** Việc kiểm tra đầy đủ 8 bước, trả về `TraceStep` và giữ nguyên tắc *fail-closed* làm tăng thời gian thực thi so với chỉ cộng `base + offset` trần, nhưng là điều kiện bắt buộc để phát hiện lỗi bảo vệ và hỗ trợ truy vết giáo dục.
5. **Hạn chế:** Vì là trình mô phỏng chạy trên CPython (`~15 µs/req`), tốc độ tuyệt đối chậm hơn nhiều bậc so với MMU phần cứng (`~ns`), nên số liệu chỉ mang ý nghĩa **so sánh tương đối về độ phức tạp và xu hướng mở rộng**.

---

## 6. QUẢN LÝ NHÓM VÀ ĐÓNG GÓP (Q6)

### 6.1. Kế hoạch thực hiện 8 tuần

| Tuần | Mục tiêu chính | Đầu ra / Bằng chứng repo | Trạng thái |
|---:|---|---|---|
| 1 | Khởi tạo repo, phân tích đề bài `OS_MEM_12`, chốt giả định & format CSV | `README.md`, `input/segments_normal.csv` | Hoàn thành |
| 2 | Thiết kế mô hình, pseudocode 8 bước, invariant & oracle tính tay | Mục 1–2 báo cáo, `hand_oracle_translate` | Hoàn thành |
| 3 | Cài đặt lõi thuật toán thuần & bộ dữ liệu kiểm thử thường/biên/lỗi | `src/segmentation_core.py`, `input/requests_*.csv` | Hoàn thành |
| 4 | Cài đặt CSV I/O, CLI và xuất bản đồ bộ nhớ ASCII | `src/csv_io.py`, `src/cli.py`, `output/trace_*.csv` | Hoàn thành |
| 5 | Xây dựng REST API (`http.server`) & Web GUI trực quan SVG | `src/server.py`, `src/web/` | Hoàn thành |
| 6 | Viết test tự động, kiểm thử ngẫu nhiên 500 ca, CI GitHub Actions & sửa lỗi hồi quy | `tests/test_oracle.py`, `.github/workflows/ci.yml` | Hoàn thành |
| 7 | Chạy stress/performance benchmark, hoàn thiện số liệu thực tế | `scripts/benchmark.py`, `output/benchmark_results.csv` | Hoàn thành |
| 8 | Hoàn tất báo cáo 8–12 trang, quay video demo công khai & rà soát nộp bài | `docs/REPORT_OS_MEM_12.md`, `[ĐIỀN LINK VIDEO]` | Đang hoàn tất |

### 6.2. Phân công và tuyên bố đóng góp (*Contribution Statement*)

| Thành viên | Phần việc phụ trách | Tệp / Bằng chứng repo chính | Tự đánh giá (%) |
|---|---|---|---|
| `[ĐIỀN TÊN TV1]` | Thiết kế thuật toán lõi 8 bước, kiểm tra overlap, phân mảnh ngoài | `src/segmentation_core.py`, `git log` | `[ĐIỀN %]` |
| `[ĐIỀN TÊN TV2]` | Module CSV I/O, giao diện CLI, bản đồ ASCII, bộ dữ liệu mẫu | `src/csv_io.py`, `src/cli.py`, `input/*.csv` | `[ĐIỀN %]` |
| `[ĐIỀN TÊN TV3]` | Máy chủ HTTP REST API, Web GUI, bản đồ SVG, xử lý tương tác | `src/server.py`, `src/web/*` | `[ĐIỀN %]` |
| `[ĐIỀN TÊN TV4]` | Test oracle, benchmark, CI, tài liệu README và báo cáo | `tests/*`, `scripts/*`, `README.md`, `docs/*` | `[ĐIỀN %]` |

*(Mỗi thành viên xác nhận hiểu rõ mã nguồn mình phụ trách và có thể giải thích / chạy lại test tương ứng khi giảng viên kiểm tra.)*

### 6.3. Tự đánh giá rủi ro và giảm thiểu

| Rủi ro | Mức độ | Biện pháp đã áp dụng |
|---|---|---|
| Sai lỗi biên *off-by-one* (`offset <= limit` thay vì `< limit`) | Cao | Bắt buộc kiểm tra `0 <= offset < limit` + test riêng `B02/B03/B04/B05/B06/B07/B08` |
| Sai lệch kết quả giữa lõi Python và giao diện Web | Trung bình | Web GUI gọi trực tiếp REST API Python (`/api/translate`, `/api/batch`), không tính toán lại |
| Không chạy được trên máy chấm do thiếu thư viện `pip` | Cao | Dùng 100% thư viện chuẩn Python 3 + CI workflow kiểm tra sạch |
| Thành viên không khớp bằng chứng đóng góp trên Git | Trung bình | Khuyến nghị chia commit theo từng module, tạo Issue/PR trên GitHub trước khi nộp |

---

## 7. KẾT LUẬN, NGUỒN VÀ PHỤ LỤC

### 7.1. Kết luận và hướng cải tiến

Đồ án `OS_MEM_12` đã biến cơ chế *Segmentation* từ lý thuyết trên sách thành một sản phẩm phần mềm chạy độc lập, không cần cài thư viện ngoài, có lõi thuật toán tách bạch, giao diện CLI/Web GUI trực quan, bộ test oracle đạt 12/12 và số liệu benchmark tái lập được.

**Hướng cải tiến hợp lý trong phạm vi môn học:**
1. Hỗ trợ **cấp phát động & chống phân mảnh (*compaction*)**: thêm chiến lược *First-Fit / Best-Fit / Worst-Fit* và thao tác dồn segment để quan sát `F_ext` giảm về `0%`.
2. Bổ sung **segment mở rộng xuống (*expand-down*)** cho `STACK` giống kiến trúc x86.
3. Mô phỏng **Segmentation có phân trang (*Paged Segmentation*)** kết hợp `TLB` để đối sánh độ trễ và phân mảnh trong (*internal fragmentation*) với phân mảnh ngoài.
4. Bổ sung **giới hạn đồng thời / đọc ghi khóa** khi nhiều tiến trình cùng chia sẻ một `SHARED_RO`/`SHARED_RW` segment.

### 7.2. Tài liệu tham khảo (5 nguồn)

1. Silberschatz, A., Galvin, P. B., & Gagne, G. (2018). *Operating System Concepts* (10th ed.), Chapter 9: Main Memory (Section 9.2 — Segmentation). Wiley.
2. Arpaci-Dusseau, R. H., & Arpaci-Dusseau, A. C. (2018). *Operating Systems: Three Easy Pieces (OSTEP)*, Chapter 16: Segmentation. Arpaci-Dusseau Books. https://pages.cs.wisc.edu/~remzi/OSTEP/vm-segmentation.pdf
3. Tanenbaum, A. S., & Bos, H. (2023). *Modern Operating Systems* (5th ed.), Chapter 3: Memory Management. Pearson.
4. Stallings, W. (2018). *Operating Systems: Internals and Design Principles* (9th ed.), Chapter 7: Memory Management (Segmentation & Protection). Pearson.
5. Intel Corporation (2024). *Intel® 64 and IA-32 Architectures Software Developer's Manual, Volume 3A: System Programming Guide, Part 1*, Chapter 3: Protected-Mode Memory Management (Segment Descriptors & Limit Checking).

### 7.3. Khai báo sử dụng AI

- **Công cụ hỗ trợ:** Trợ lý AI lập trình (Antigravity / Gemini) được sử dụng để gợi ý cấu trúc mã nguồn mô phỏng thuần Python, thiết kế khung giao diện HTML/CSS/JS, sinh test suite, kịch bản benchmark và rà soát trình bày báo cáo.
- **Tự kiểm chứng của nhóm:** Nhóm đã kiểm tra chéo toàn bộ logic bằng test oracle độc lập (`tests/test_oracle.py`), phát hiện và sửa lỗi phân loại khoảng liền kề `S3+S2+S4` trong `analyze_memory_map()`, xác minh trực tiếp API và chạy lại toàn bộ benchmark (`scripts/benchmark.py`). `[ĐIỀN XÁC NHẬN CỦA TỪNG THÀNH VIÊN TRƯỚC KHI NỘP.]`

### 7.4. Phụ lục tệp minh chứng trong repository

- **Báo cáo kiểm thử:** `output/test_report.txt`, `output/test_report.json` (`12 tests`, `0 failures`, `0 errors`, `597.1 ms`).
- **Kết quả dịch địa chỉ CSV:** `output/trace_normal.csv`, `output/trace_boundary.csv`, `output/trace_protection.csv`, `output/trace_demo_all.csv`.
- **Bản đồ bộ nhớ ASCII:** `output/memory_map_normal.txt`, `output/memory_map_overlap.txt`.
- **Dữ liệu benchmark:** `output/benchmark_results.csv`, `output/benchmark_summary.md`.
- **Link repository:** https://github.com/lat71920-sudo/project-alpha
- **Link video demo:** `[ĐIỀN LINK VIDEO DEMO CÔNG KHAI]`
