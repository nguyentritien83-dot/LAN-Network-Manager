# Cảnh báo ra điện thoại qua Telegram (LNM B8.4) – hướng dẫn

**Trạng thái: DEV. Đã kiểm bằng Telegram GIẢ trên Linux; CHƯA gửi tin thật, CHƯA chạy trên Windows.** Chỉ coi là dùng được sau bước 5.

## 1. Chức năng
- Khi Giám sát phát hiện **mất kết nối** → gửi 1 tin; khi **có lại** → gửi 1 tin (kèm giờ có lại và thời gian mất). Độ trễ cao: chưa gửi (theo chỉ định).
- Nội dung chỉ gồm: nhãn (tùy chọn), tên thiết bị, IP nội bộ, giờ. **Không có dữ liệu bệnh nhân.**
- Mặc định **TẮT**. Chạy ở luồng riêng, không làm chậm việc ping. Tối đa 10 tin/phút (tin dư được lược và báo số lượng ở tin kế tiếp).
- Thanh báo đỏ + âm thanh trên màn hình vẫn là kênh chính; điện thoại là kênh bổ sung. **Nếu máy chạy LNM mất Internet thì tin không gửi được** (thử lại 1 lần, thất bại được ghi nhật ký, màn Giám sát hiện "THẤT BẠI").

## 2. Việc anh cần làm một lần (trên Telegram)
1. Mở @BotFather → `/newbot` → đặt tên → nhận **token** (chuỗi dạng `123456789:AA…`). **Không gửi token cho ai, kể cả Claude.**
2. Tạo nhóm **riêng** cho Phòng CNTT, thêm bot vào nhóm, gửi 1 tin bất kỳ vào nhóm.
3. Cho phép máy chạy LNM ra `api.telegram.org` cổng 443 (HTTPS). Không mở thêm gì khác.

## 3. Cài đặt trên máy Windows (token nhập tại máy, bảo vệ DPAPI)
Trong thư mục chứa `LNM_B8.exe` (hoặc dùng `python tools\lnm_notify_tool.py` thay cho `LNM_B8.exe notify`):
```
.\LNM_B8.exe notify setup      # nhập token (ẩn), chọn nhóm nhận; thông báo vẫn TẮT
.\LNM_B8.exe notify test       # gửi 1 tin thử – xem điện thoại
.\LNM_B8.exe notify enable     # bật
.\LNM_B8.exe notify status
.\LNM_B8.exe notify check-logs # xác nhận không có token trong nhật ký/cấu hình
```
Khác: `notify find-chat` (liệt kê id nhóm), `notify disable`, `notify remove` (đổi tên tệp token thành `.removed`, không xóa).
Dữ liệu: `<thư mục dữ liệu>\notify\notify.json` (không chứa token), `telegram_token.dpapi` (chỉ tài khoản Windows này đọc được), `notify_log.jsonl` (giờ, sự kiện, kết quả; không có token).
Màn **Giám sát** có thẻ "Thông báo điện thoại" hiển thị trạng thái, lần gửi gần nhất và nút "Gửi tin thử".

## 4. An toàn
- Token chỉ nằm trong tệp DPAPI. Địa chỉ API cố định trong mã (`https://api.telegram.org`), không đổi được bằng cấu hình; không theo chuyển hướng; lỗi không in URL.
- Lộ token → vào @BotFather `/revoke`, rồi `notify setup` lại.
- Tin đi qua máy chủ Telegram (bên thứ ba, ngoài bệnh viện): tên thiết bị và IP nội bộ sẽ rời mạng bệnh viện. **Đây là quyết định chính sách của Phòng CNTT/Ban Giám đốc**; nếu cần, đặt tên thiết bị trung tính (vd "Máy chủ 1") và dùng `label` ngắn.
- Không chạm HIS, không sửa cấu hình mạng, không SNMP SET; chỉ gửi đi, không nhận lệnh từ Telegram.

## 5. Kiểm thử bắt buộc trên Windows
| # | Việc | Đúng khi |
|---|------|----------|
| 1 | `notify setup` → `notify test` | điện thoại nhận tin thử |
| 2 | `notify enable`; mở LNM_B8.exe → Giám sát → thẻ thông báo | trạng thái READY |
| 3 | Thêm 1 thiết bị KHÔNG quan trọng, bắt đầu giám sát, rút/tắt thiết bị đó | nhận tin "MẤT KẾT NỐI"; cắm lại → "ĐÃ CÓ LẠI" |
| 4 | `notify check-logs` | không thấy token |
| 5 | Rút mạng Internet của máy LNM rồi tạo sự kiện | màn hình báo đỏ vẫn chạy; nhật ký ghi thất bại |
**Không thử mất kết nối trên HIS/PACS/EMR/router/switch lõi.**

## 6. Hoàn tác
`notify disable` (hoặc `notify remove`). Mã cũ: `*.bak_b8_4` (service.py, app_core.py, server.py, app.js, lnm_exe_entry.py). Xóa thư mục `lnm_notify` thì ứng dụng tự quay về không thông báo (NOT_INSTALLED).
