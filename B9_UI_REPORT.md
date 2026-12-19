# B9 – Redesign giao diện LNM (báo cáo bàn giao, DEV)

## Phạm vi đã sửa (chỉ 3 file tĩnh)
- `app/lnm_ui/static/index.html` – khung mới: sidebar navy, topbar, vùng thông báo (toast).
- `app/lnm_ui/static/style.css` – Design System mới (token màu/chữ/khoảng cách, nút, form, bảng, card KPI, toast, phân trang, topology).
- `app/lnm_ui/static/app.js` – điều hướng theo nhóm, Dashboard mới, Topology có icon + zoom/kéo, Alert Center có lọc/tìm kiếm, card Telegram dùng chung, phân trang bảng, toast thành công/thất bại.
- Sao lưu: `*.bak_b9_ui` cạnh từng file. **Rollback:** chép đè 3 file `*.bak_b9_ui` về tên gốc (bỏ đuôi), khởi động lại LNM.
- KHÔNG sửa: `server.py`, `app_core.py`, `views.py`, `lnm/`, `lnm_notify/`, DPAPI, API, dữ liệu, script build EXE.

## Ánh xạ yêu cầu → màn hình hiện có (không tạo module mới)
| Yêu cầu | Màn hình |
|---|---|
| Dashboard | Tổng quan |
| Giám sát mạng, Telegram | Giám sát; card Telegram cũng có ở Cài đặt |
| Topology | Topology |
| Quản lý thiết bị / IP | Mạng thật, Discovery, Subnet |
| Interface/Port | Link Speed, Băng thông |
| Network Loop | Không có màn riêng (backend B6 không đánh giá loop): hiện huy hiệu loop ở Topology và Tổng quan |
| Alert Center | Trung tâm cảnh báo |
| Discovery/Scan, Lịch sử, Cấu hình | Discovery + Chạy quy trình, Lịch sử chạy, Cài đặt |

## Thay đổi chính
- **Dashboard:** 6 thẻ số liệu lấy từ `/api/monitor`, `/api/alerts`, `/api/lan`, `/api/dashboard`; biểu đồ vòng tình trạng thiết bị giám sát; thanh trạng thái IP Discovery; hoạt động gần đây (nhật ký sự cố); cảnh báo cần xử lý. Chưa có dữ liệu thì hiện "chưa có", không bịa số.
- **Topology:** icon SVG (Router, Switch, PC/đầu cuối, Server, chưa xác định); Server chỉ được vẽ khi thiết bị nằm trong nhóm máy chủ ở Giám sát; viền đỏ khi mất kết nối; cuộn để phóng/thu, kéo để di chuyển, nút +, −, Vừa khung. Đèn nháy B8.6, JSON chi tiết và dữ liệu nút/liên kết giữ nguyên.
- **Alert Center:** thẻ đếm theo mức; bảng "Sự cố giám sát" (thời gian, thiết bị, nội dung, trạng thái xử lý) và bảng cảnh báo phân tích; sắp Nghiêm trọng trước; lọc theo mức + tìm kiếm; nút "Đã biết tất cả sự cố".
- **Telegram:** hiển thị đúng mã trạng thái backend (READY, OFF, NOT_CONFIGURED, NO_TOKEN, CONFIG_ERROR, NOT_INSTALLED) kèm diễn giải; nút "Gửi tin thử" luôn hiện, chỉ bật khi READY; thời điểm gửi gần nhất.
- **UX:** toast thành công/thất bại, nút trạng thái loading/disabled, phân trang 25 dòng (Discovery, Mạng thật, Lịch sử, Cảnh báo). Hộp xác nhận `confirm()` chỉ còn ở thao tác xóa thiết bị giám sát và thoát ứng dụng.

## Kiểm thử (Linux, Chromium/Playwright; KHÔNG phải Windows)
- `pytest tests`: **1275 passed, 15 skipped, 0 failed** (bằng baseline trước khi sửa; không sửa test nào).
- Ảnh chụp 1366×768 (tất cả màn chính), 1600×900 và 1920×1080 (Tổng quan): **0 lỗi console/CSP**.
- Zoom/kéo topology chạy đúng; click nút vẫn mở JSON chi tiết.
- Trong quá trình làm đã tìm và sửa 2 lỗi do chính thay đổi này gây ra: xung đột tên lớp `.brand`, và chữ "null" in ra khi bảng không có phân trang.

## Giới hạn / lỗi còn tồn tại
1. **Chưa kiểm thử trên Windows** và chưa dựng lại EXE (`BUILD_LNM_B8_SINGLE_EXE.bat`): cần chạy lại trên máy Windows.
2. Font: CSP chỉ cho `'self'`, nên dùng `Inter → Segoe UI`; Inter chỉ hiện khi máy đã cài, thường Windows dùng Segoe UI.
3. Không có phân loại Server/PC trong dữ liệu topology (chỉ có kind ENDPOINT); Server chỉ nhận diện qua nhóm ở Giám sát.
4. Cảnh báo phân tích (`/api/alerts`) không có dấu thời gian/thiết bị/trạng thái xử lý; các cột này chỉ có ở "Sự cố giám sát".
5. Các file SHA256SUMS cũ chưa được tạo lại cho 3 file đã sửa.
6. Bố cục tối ưu cho ≥1366px; dưới 900px chỉ ở mức dùng được.

## Chạy bản mới
`CHAY_LNM.bat` (hoặc `python -m lnm_ui` trong thư mục `app`). Mở lại trang bằng Ctrl+F5 để bỏ bộ nhớ đệm trình duyệt.
