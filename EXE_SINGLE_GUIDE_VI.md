# LNM B8.6 – MỘT file exe duy nhất để cài trên máy

**Trạng thái: DEV. `LNM_B8_Setup.exe` Windows CHƯA được dựng và CHƯA kiểm thử.** Đã kiểm bản dựng Linux cùng mã (cài, chạy bản đã cài, gỡ).

## 1. Dựng (một lần, máy Windows có `py -3.13` 64-bit, có Internet để pip tải PyInstaller 6.22.3)
```
& "<thư mục giải nén>\LNM_B8_6_DEV\app\exe_build\BUILD_LNM_B8_SINGLE_EXE.bat"
```
Kết quả: `exe_build\out_single_<thời gian>\LNM_B8_Setup.exe` (1 file) + `LNM_B8_Setup.exe.sha256.txt`. Mỗi lần dựng ra thư mục mới, không ghi đè.
Kiểu một file (onefile): khởi động chậm hơn vài giây (tự giải nén vào thư mục tạm) và **dễ bị Symantec/Defender cảnh báo hơn** kiểu thư mục, vì chưa ký số. Không đổi cấu hình diệt virus; nếu bị chặn, báo ký sư (ký số bằng chứng thư của bệnh viện hoặc gửi mẫu cho nhà cung cấp).

## 2. Cài trên máy (không cần Administrator)
Chép **một file** `LNM_B8_Setup.exe` sang máy cần cài, bấm đúp → menu:
`1) Cài đặt (khuyên dùng)` / `2) Chạy ngay, không cài` / `3) Thoát`.
Chọn 1 → chương trình tự:
- chép vào `%LOCALAPPDATA%\Programs\LNM\LNM_B8.exe` (bản cũ nếu có được đổi tên `.bak_<giờ>`, không xóa),
- tạo shortcut **LAN Network Manager** ở Desktop và Start Menu,
- đăng ký mục Gỡ cài đặt (Cài đặt › Ứng dụng › LAN Network Manager; chỉ cho người dùng hiện tại),
- hỏi có mở ngay không. Từ đó bấm shortcut để chạy (tự mở trình duyệt `http://127.0.0.1:8765`; cửa sổ nhỏ ở thanh tác vụ là máy chủ, thoát bằng "Thoát ứng dụng").
Cài không cần menu: `LNM_B8_Setup.exe install --silent` (tùy chọn `--dest <thư mục>`, `--no-shortcuts`, `--no-registry`).
Dữ liệu ở `%LOCALAPPDATA%\LNM\data` (đặt `LNM_DATA_DIR` nếu muốn thư mục khác). Cảnh báo Telegram: xem `NOTIFY_GUIDE_VI.md` (lệnh `LNM_B8.exe notify setup`).

## 3. Gỡ cài đặt
Cài đặt › Ứng dụng › LAN Network Manager › Gỡ, hoặc `"%LOCALAPPDATA%\Programs\LNM\LNM_B8.exe" uninstall`. Bộ gỡ: xóa 2 shortcut và mục đăng ký do chính nó tạo, **đổi tên** chương trình thành `LNM_B8.exe.removed_<giờ>` (anh tự xóa nếu muốn). **Không động tới dữ liệu.**

## 4. Kiểm thử bắt buộc trên Windows (dán kết quả cho ký sư)
| # | Việc | Đúng khi |
|---|------|----------|
| 1 | Bấm đúp `LNM_B8_Setup.exe` → chọn 1 | in `Da cai: …\LNM_B8.exe`, 2 dòng shortcut, dòng Go cai dat |
| 2 | Bấm shortcut Desktop | trình duyệt mở giao diện; Topology/Giám sát/Mạng thật có đèn |
| 3 | Cài › Ứng dụng | có mục LAN Network Manager |
| 4 | Thoát ứng dụng; chạy lại Setup lần 2 chọn 1 | bản cũ thành `.bak_…`, cài lại OK |
| 5 | Gỡ cài đặt | shortcut biến mất, dữ liệu còn nguyên |

## 5. Giới hạn
Chưa ký số; shortcut/registry/PowerShell chưa kiểm trên Windows; chỉ cài theo người dùng (máy dùng chung nhiều tài khoản phải cài từng tài khoản); onefile khởi động chậm.
