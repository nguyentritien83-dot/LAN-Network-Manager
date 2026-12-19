# B7 – BACKLOG (ghi nhận, CHƯA sửa)

Cập nhật B7.5 (2026-12-16). Các mục dưới đây là việc ghi nhận theo chỉ thị Technical Lead; **không có mục nào được sửa trong B7.5**.

## BL-01 – Lỗi hiển thị: ba đường dẫn tệp xuất dính liền ở màn Báo cáo
- Nguồn: bằng chứng W13 (B7.4), ảnh `Screenshot 2026-12-15 155722.png` (sha256 `364a062fbe82a157cae3c581ecb3402c482ba8e57d56f0a263d495ae9e28582e`).
- Hiện tượng: sau khi bấm "Xuất báo cáo", dòng thông báo "Đã xuất 3 tệp" liệt kê ba đường dẫn (`…devices.csv`, `…steps.csv`, `…issues.csv`) liền nhau không có dấu ngăn cách, đọc thành một chuỗi.
- Phạm vi: **lỗi hiển thị**. Danh sách "Các báo cáo đã xuất" bên dưới hiển thị đúng ba dòng riêng (359 B, 153 B, 1186 B). **Chưa có bằng chứng ảnh hưởng dữ liệu**; định dạng và nội dung CSV/JSON xuất không bị thay đổi hay nghi ngờ.
- Trạng thái: BACKLOG, chưa sửa (Technical Lead quyết định, B7.5 mục D).

## BL-02 – Race trong `TestShutdown::test_thoat_ung_dung` (phát hiện trong B7.5, chờ Technical Lead)
- Hiện tượng: test kiểm tra `shutdown_requested.is_set()` ngay khi nhận phản hồi 200 của `/api/shutdown`.
- Nguyên nhân (đọc mã): `lnm_ui/server.py` gửi phản hồi (`_json(200, …)`, dòng 268) **trước** khi đặt cờ (`shutdown_requested.set()`, dòng 269). Máy khách có thể kiểm tra cờ trước khi luồng xử lý kịp đặt.
- Bằng chứng: Linux (Python 3.13), CPU bận (6 tiến trình song song): 15/120 và 9/60 lần fail với `assert False` ở dòng 566 của `tests/test_ui.py`; chạy riêng: 5/5 pass; toàn bộ bộ test: 1 lần fail trong 2 lần đầu của B7.5. Windows: 30/30 + 1 lần pass (B7.4).
- Không do B7.3/B7.5 gây ra (đoạn mã này không đổi từ trước). Không sửa app hay test trong B7.5.
- Gợi ý để quyết định (chưa làm): (a) đảo thứ tự trong app: đặt cờ trước khi gửi phản hồi; hoặc (b) test chờ cờ có hạn (`wait(timeout)`).

## BL-03 – Python 3.14/3.15 chưa kiểm chứng
- Sau B7.5 `run_lnm.bat` chỉ tự chọn 3.13 > 3.12 > 3.11 > 3.9. Máy pilot hiện chỉ có 3.14.10 và 3.15.2 nên `run_lnm.bat` sẽ báo "Khong tim thay Python phu hop" và thoát mã 3 trên máy đó. Cần quyết định: cài Python 3.13 trên máy pilot, hoặc mở rộng ma trận kiểm chứng.

## Cap nhat B7.6 (2026-12-16)
- BL-01: DA SUA (kiem tra bang Chromium tren Linux; Windows NOT TESTED).
- BL-02: DA SUA o test (phuong an b).
- BL-03: VAN MO. Bo test chay duoc tren Python 3.14 (Linux); chua co bang chung Windows sach, run_lnm.bat chua doi.

## Cap nhat B7.7 (2026-12-16)
- BL-03: DA SUA cho 3.14 (bang chung Windows 3.14.10). 3.15: chua ho tro.
- Con mo: pytest tren Windows cho B7.6/B7.7 (NOT TESTED); dong "Du lieu:" cua launcher in duong dan mac dinh du co --data-dir (chi hien thi).
