# B6 – Báo cáo triển khai: MVP UI (Demo/Fixture)

Trạng thái: **hoàn thành phần triển khai, chờ Technical Lead đánh giá**. Không tự tuyên bố nghiệm thu.

## 1. Kiến trúc
- Gói mới `lnm_ui/` (ngoài `lnm/`, nên không đụng bài kiểm tra cô lập của B1).
- Ứng dụng web cục bộ bằng `http.server` (stdlib), **chỉ nghe 127.0.0.1**, giao diện một trang JS thuần (DOM `textContent`, không `innerHTML`), sơ đồ topology bằng SVG. Không thêm thư viện.
- `AppController` gọi trực tiếp `IntegratedService.run` (1 subnet) và `run_multi` (≥2 subnet) của B4 trong luồng nền, mỗi lần một tác vụ (409 BUSY nếu trùng). UI không viết lại logic Discovery/Link Speed/Topology.
- Dữ liệu: `JsonStore` dưới `<data_dir>/store`, log `<data_dir>/logs` (đã lọc bí mật), báo cáo `<data_dir>/reports/export-<thời gian>/` (mỗi lần xuất một thư mục mới, không ghi đè).

## 2. Mốc
| Mốc | Nội dung | Bằng chứng |
|---|---|---|
| B6.1 | Khung UI + Dashboard, chế độ Demo/Fixture, Operational = NOT AVAILABLE | lnm_ui/*, TestStartup, TestSecurity |
| B6.2 | Discovery (trạng thái IP, nguồn/thời gian/lý do) + Link Speed (lý do phân loại) | views.discovery_view/linkspeed_view, TestRun |
| B6.3 | Topology (SVG, không tự xác nhận LOOP, HIS GE21+GE22 là PortGroup khai báo) + Alert Center | TestRun, TestAlerts |
| B6.4 | Integrated Snapshot, xuất CSV/JSON, lịch sử chạy, tác vụ bị gián đoạn → INTERRUPTED | TestReports, TestFailuresAndHistory |
| B6.5 | Kiểm thử, launcher, gói zip, báo cáo | B6_TEST_REPORT.md, run_lnm.bat, dist/LNM_B6_portable.zip |

## 3. Màn hình
Dashboard, Dải IP/Subnet, Chạy quy trình, Discovery, Link Speed, Topology, Cảnh báo (INFO/WARNING/CRITICAL), Báo cáo, Lịch sử, Cài đặt. Tiếng Việt mặc định; tiếng Anh mới chỉ có nhãn điều hướng.

## 4. An toàn
Host whitelist (chống DNS rebinding), token CSRF mỗi tiến trình cho mọi POST, giới hạn body 64 KB, chống duyệt thư mục khi tải báo cáo, CSP `default-src 'self'`, `X-Frame-Options: DENY`, `no-store`. CSV chống formula injection. Không quét mạng, không SNMP, không Agent, `allow_network=False`, `read_only=True`. Không lưu mật khẩu/secret.

## 5. Nguyên tắc dữ liệu
- IP: ACTIVE/LIKELY_IN_USE/POSSIBLY_FREE/UNKNOWN/EXCLUDED hiển thị đúng trạng thái B2; CONFLICT là **cờ (badge)** lấy từ dữ liệu có sẵn, không phải trạng thái IP của B2. POSSIBLY_FREE ghi "có thể trống (chưa xác nhận)".
- Không có số "IP trống". Chưa có dữ liệu → `NOT AVAILABLE`.
- Subnet thứ hai trong hồ sơ `multi` được **suy ra** từ fixture (đổi `10.99.0.` → `10.99.1.`), chỉ để minh hoạ nhiều subnet; không phải dữ liệu thật.
- Cảnh báo là phân loại của UI trên dữ liệu B4 đã có, không tạo cảnh báo suy diễn mới.

## 6. Giới hạn / chưa làm
- **Windows: NOT TESTED** (kể cả `run_lnm.bat`, giao diện trên Windows). Chưa có bằng chứng, không tuyên bố hỗ trợ.
- **Không có installer**; chỉ có gói zip portable (cần Python 3.9+).
- Operational mode: NOT AVAILABLE. Chưa kiểm chứng với dữ liệu thật.
- Bố cục topology đơn giản theo lớp; tiếng Anh một phần.
- Test trình duyệt (Chromium/Playwright) chỉ chạy được trên Python có playwright (3.13); trên 3.9 bị bỏ qua.

## 7. Tệp
Tạo mới: lnm_ui/ (8 tệp), tests/test_ui.py, run_lnm.bat, README_B6.txt, tools/build_portable_zip.py, B6_BASELINE_HASH.txt, hai báo cáo B6. Sửa: DEPLOY_WINDOWS.md (mục 9), CHANGELOG.md. Sao lưu: *.bak_b6_start. Hoàn tác: xem CHANGELOG.
