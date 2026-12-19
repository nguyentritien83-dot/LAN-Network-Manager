# Biểu tượng LNM ngoài màn hình (Desktop)

## Cài (1 lần)
1. Giải nén **toàn bộ** file zip vào thư mục cố định, ví dụ `C:\LNM` (không chạy trực tiếp trong file zip, không để ở thư mục Temp).
2. Bấm đúp `CAI_BIEU_TUONG_DESKTOP.bat`.
3. Trên Desktop và Start Menu xuất hiện **LAN Network Manager (LNM)** (icon xanh navy, đường nhịp trắng).

## Dùng hằng ngày
Bấm đúp biểu tượng. Trình duyệt tự mở `http://127.0.0.1:8765`. Cửa sổ đen **thu nhỏ ở thanh tác vụ** là máy chủ LNM: đừng đóng khi đang dùng. Muốn tắt hẳn: Cài đặt → **Thoát ứng dụng**.
Yêu cầu giống `CHAY_LNM.bat`: máy đã có Python 3.13 (hoặc 3.12/3.11/3.9/3.14) 64-bit.

## Gỡ biểu tượng
Bấm đúp `GO_BIEU_TUONG_DESKTOP.bat` (chỉ xóa 2 shortcut; không động tới ứng dụng và dữ liệu ở `%LOCALAPPDATA%\LNM\data`).

## Lưu ý
- Nếu di chuyển thư mục LNM, chạy lại `CAI_BIEU_TUONG_DESKTOP.bat` để tạo lại biểu tượng.
- Hai script chưa được kiểm thử trên Windows (môi trường làm việc là Linux). Nếu báo lỗi, dán nguyên văn thông báo.
- Muốn **một file .exe cài đặt** thay cho cách này: chạy `app\exe_build\BUILD_LNM_B8_SINGLE_EXE.bat` trên Windows (xem `EXE_SINGLE_GUIDE_VI.md`); bản đó cũng tự tạo biểu tượng Desktop.
