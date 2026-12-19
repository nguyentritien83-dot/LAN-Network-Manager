# B8.4 – báo cáo gửi cảnh báo ra điện thoại (DEV)
Chỉ đạo: gửi cảnh báo ra điện thoại; chọn Telegram bot; sự kiện: mất kết nối + có lại.
## Tệp mới
`app/lnm_notify/{__init__,config,message,telegram,controller,dpapi}.py`, `app/tools/lnm_notify_tool.py`, `app/tests/test_b8_notify.py` (32 test), `NOTIFY_GUIDE_VI.md`, `B8_4_NOTIFY_REPORT.md`.
## Tệp sửa (bổ sung; sao lưu `.bak_b8_4`)
- `lnm/modules/monitor/service.py`: thêm tham số tùy chọn `on_event` + `_emit` (gọi lại khi mở/đóng sự cố; lỗi callback bị nuốt, không ảnh hưởng ping). Không import mạng trong `lnm/`.
- `lnm_ui/app_core.py`: tạo `NotifyController` lazily (ImportError → NOT_INSTALLED), `notify_status()`, `notify_test()`, đóng khi thoát.
- `lnm_ui/server.py`: `GET /api/notify`, `POST /api/notify/test` (POST cần token phiên như mọi POST).
- `lnm_ui/static/app.js`: thẻ "Thông báo điện thoại" trên màn Giám sát (không dùng innerHTML).
- `tools/lnm_exe_entry.py`, `exe_build/lnm_b8.spec`: lệnh `notify`, gom `lnm_notify`.
Không sửa test cũ nào; không đổi cấu trúc dữ liệu hiện có.
## Kiểm thử (Linux, Python 3.13; Telegram GIẢ ở 127.0.0.1; DPAPI GIẢ)
- Toàn bộ `pytest tests`: 1263 passed, 15 skipped, 0 failed (1231 cũ + 32 mới). Không test nào kết nối Internet.
- Phủ: mặc định tắt; từ chối trường bí mật/địa chỉ API trong cấu hình; nội dung tin; lỗi 401/500/API/timeout/chuyển hướng; không lộ token trong tệp/nhật ký/lỗi; không chặn vòng giám sát khi máy chủ chậm; giới hạn tần suất; chỉ gửi sự kiện đã chọn; tích hợp MonitorService (mất→có lại = đúng 2 tin) và qua AppController; callback lỗi không làm hỏng giám sát; API + 403 khi thiếu token; công cụ dòng lệnh (setup/find-chat/test/enable/check-logs); bản dựng PyInstaller Linux chạy lệnh `notify`; ảnh chụp thẻ trên giao diện.
## CHƯA kiểm thử
Gửi tin thật tới Telegram, DPAPI thật, `.exe` Windows, getpass trên console Windows, tường lửa/proxy bệnh viện, độ tin cậy dài ngày. Các giới hạn: mất Internet thì không có tin; chưa gửi "độ trễ cao".
