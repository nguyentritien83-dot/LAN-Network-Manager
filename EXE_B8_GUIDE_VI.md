# LNM B8.3 – dựng LNM_B8.exe (thư mục) và giao diện mới

**Trạng thái: DEV. `.exe` Windows CHƯA được dựng và CHƯA kiểm thử; không phải bản phát hành.** Gói gốc anh gửi (LNM_B8_2_DEV, SHA256 ZIP `5b83767a…1bb28`) không bị sửa; đây là bản sao đã làm lại giao diện.

## 1. Dựng exe (máy Windows có `py -3.13` 64-bit, có Internet để pip tải PyInstaller 6.22.3)
1. Giải nén ZIP vào `D:\LNM\app\LNM_B8_3_DEV`.
2. PowerShell: `& "D:\LNM\app\LNM_B8_3_DEV\app\exe_build\BUILD_LNM_B8_EXE.bat"`
3. Ra `app\exe_build\out_<thời gian>\dist\LNM_B8\LNM_B8.exe`, `LNM_B8_EXE_WIN_x64.zip`, `LNM_B8_EXE_HASHES.txt` (SHA256 từng tệp + ZIP). Mỗi lần dựng ra thư mục mới, không ghi đè.
Kiểu thư mục (onedir), chưa ký số: Symantec/Defender có thể cảnh báo – không đổi cấu hình diệt virus; báo ký sư.

## 2. Chạy
`LNM_B8.exe` (nhấp đúp hoặc `.\LNM_B8.exe`) → mở `http://127.0.0.1:8765`. Dữ liệu mặc định `%LOCALAPPDATA%\LNM\data`; muốn dùng thư mục khác: `set LNM_DATA_DIR=D:\LNM\data` hoặc `--data-dir`. Không chạy cùng lúc với bản khác dùng cổng 8765. Thoát bằng "Thoát ứng dụng" (hoặc đóng cửa sổ).
Phạm vi: Demo/Fixture + Giám sát ping thiết bị do người dùng chọn (chỉ khi bấm "Bắt đầu giám sát"); B8.4 thêm cảnh báo Telegram (mặc định TẮT, xem NOTIFY_GUIDE_VI.md). Không quét dải IP, không SNMP, không kết nối HIS.

## 3. Kiểm thử bắt buộc trên Windows (dán kết quả cho ký sư)
| # | Việc | Đúng khi |
|---|------|----------|
| 1 | Chạy `.\LNM_B8.exe --no-open --port 8765` | in địa chỉ 127.0.0.1:8765, không lỗi |
| 2 | Mở trình duyệt vào địa chỉ đó | giao diện mới hiển thị, 13 mục menu có biểu tượng |
| 3 | Giám sát → thêm 1 thiết bị thật (IP đã xác nhận) → Bắt đầu | trạng thái UP, độ trễ hiển thị |
| 4 | "Thoát ứng dụng" | cửa sổ đóng, cổng giải phóng |
Cảnh báo đỏ/âm thanh/ghi giờ mất–có lại trên thiết bị thật: chỉ thử trên thiết bị KHÔNG quan trọng.

## 4. Hoàn tác
Không cài vào hệ thống: đóng exe là xong. Giao diện cũ nằm ở `app\lnm_ui\static\style.css.bak_b8_3` và `index.html.bak_b8_3` (chép đè lại để về giao diện cũ). Dữ liệu không bị đổi cấu trúc.
