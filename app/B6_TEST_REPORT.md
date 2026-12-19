# B6 – Báo cáo kiểm thử

## 1. Hồi quy toàn bộ (`pytest tests`)
| Môi trường | Passed | Failed | Skipped |
|---|---|---|---|
| Python 3.9.25 | 941 | 0 | 14 |
| Python 3.11 | 941 | 0 | 14 |
| Python 3.12 | 941 | 0 | 14 |
| Python 3.13 (có Playwright+Chromium) | 946 | 0 | 9 |

Skip: 9 test chỉ chạy trên Windows (`test_windows_real.py`, không có Windows) và 5 test trình duyệt khi thiếu playwright (3.9/3.11/3.12). Không sửa test cũ để làm đẹp kết quả.
`tests/test_ui.py` có 56 test (gồm 5 test trình duyệt thật).

## 2. Phạm vi test UI theo yêu cầu
Khởi động; điều hướng (trình duyệt thật, 0 lỗi console); tích hợp B4 với fixture; trạng thái Discovery khớp B2; Link Speed + lý do; topology không tự xác nhận LOOP; HIS GE21+GE22 là PortGroup khai báo; nhiều subnet và thiết bị không MAC không bị gộp; xuất báo cáo + chống formula injection CSV; lỗi dữ liệu/service, tác vụ bị gián đoạn, thử lại; không lộ bí mật trong log; bảo mật (Host, token, body, path traversal, XSS qua hostname).

## 3. Mutation test lớp UI (22 đột biến)
- 20 KILLED (U01–U04, U07–U22; U13–U22 gồm cả cờ CONFLICT, nhãn POSSIBLY_FREE, NOT AVAILABLE trên Dashboard, toàn vẹn snapshot sau khi bổ sung test).
- **2 SURVIVED – U05, U06**: hai lớp chống duyệt thư mục (`".." in rel.split("/")` và `commonpath`) chồng nhau; mỗi lớp riêng đủ chặn mọi đầu vào đã thử. Xếp là phòng thủ nhiều lớp (tương đương), không có test hợp lý diệt được; ghi nhận trung thực.
- U16, U17, U19 ban đầu sống sót → đã thêm 2 test và diệt được; U20 được chạy lại với đột biến sửa đúng và bị diệt.

## 4. Chưa kiểm thử
Windows (launcher, giao diện, ps1): **NOT TESTED**. Operational mode: NOT AVAILABLE. Không có dữ liệu thật.

## 5. Bảo toàn
Xem B6_FINAL_HASH.txt. Mã nguồn lnm/** không đổi so với baseline B6; ipc_v2 kiểm hash.

## 6. Bổ sung sau chỉ thị khoá B6
- Thêm `tests/test_b6_security_review.py` (25 test). Hồi quy mới: Python 3.9.25 = 966 passed / 0 failed / 14 skipped; Python 3.13 = 971 passed / 0 failed / 9 skipped.
- Phát hiện và sửa 1 lỗi nhỏ có bằng chứng (nhật ký HTTP ghi chuỗi truy vấn). Chi tiết: B6_HANDOVER_REPORT.md mục 3.
- U05/U06: bằng chứng riêng từng lớp, xem B6_HANDOVER_REPORT.md mục 4.
- Trạng thái: B6 UI MVP ACCEPTED WITH CONDITIONS; Demo/Fixture ACCEPTED; Windows runtime NOT TESTED; Real network NOT TESTED; Operational mode NOT AVAILABLE.
