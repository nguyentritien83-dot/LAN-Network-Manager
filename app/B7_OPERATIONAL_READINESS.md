# B7.4 – Thiết kế chuẩn bị Operational mode (CHƯA KÍCH HOẠT)

**Trạng thái:** thiết kế/tài liệu. **Operational mode: NOT AVAILABLE.** B7 không viết adapter mạng thật, không quét, không SNMP, không kết nối thiết bị. Mọi giá trị số bên dưới là **đề xuất khởi điểm, cần Technical Lead và Phòng CNTT phê duyệt** sau pilot; không phải số liệu đã đo.

## 1. Cổng phê duyệt trước khi bật
Chỉ bật khi đủ: (1) phê duyệt bằng văn bản của Technical Lead và người có thẩm quyền mạng bệnh viện; (2) danh sách subnet được duyệt; (3) khung giờ và giới hạn tốc độ được duyệt; (4) kết quả Windows PASS có bằng chứng; (5) quyết định cách lưu credential (mục 5); (6) thử trước trên lab cô lập. Không có tệp cấu hình đơn lẻ nào được tự bật mode này: cần cờ cấu hình **và** xác nhận trên giao diện **và** mục audit.

## 2. Subnet được quản trị phê duyệt
- Allow-list tường minh `approved_subnets` (CIDR, người duyệt, ngày duyệt, hạn). Không có "quét tất cả"; mặc định rỗng.
- Từ chối CIDR rộng hơn /22 trừ khi có phê duyệt riêng; luôn từ chối dải multicast/loopback/link-local.
- Danh sách loại trừ (exclusions) áp dụng trước mọi thăm dò (đã có ở B2).
- Mỗi lần chạy ghi lại danh sách subnet thực tế đã duyệt đang dùng.

## 3. Adapter ICMP/ARP có kiểm soát
- Giao diện adapter **chỉ đọc** (như B1/B2): trả quan sát (thời gian, nguồn, trạng thái); không có phương thức ghi/đổi cấu hình.
- Giới hạn tốc độ (đề xuất): ≤ 50 gói/giây toàn cục, ≤ 10 gói/giây trên mỗi subnet; hàng đợi tuần tự theo subnet; không quét song song nhiều subnet lúc đầu.
- Timeout mỗi thăm dò (đề xuất 1 giây ICMP), tối đa 1 lần thử lại; tổng thời gian tối đa mỗi lần chạy (đề xuất 15 phút) rồi tự dừng và báo PARTIAL.
- ARP chỉ đọc bảng ARP của máy chạy LNM trong subnet cùng L2; không tạo ARP giả; không ghi.
- Ghi rõ giới hạn: ICMP bị chặn ≠ IP trống (giữ nguyên nguyên tắc B2: không suy diễn IP trống).
- Quyền: ICMP thô trên Windows có thể cần cơ chế khác; **cần quyết định** (dùng lệnh `ping` của hệ điều hành hay API IcmpSendEcho) và đánh giá quyền (có cần Administrator không).

## 4. Quy trình Discovery có kiểm soát
Lên lịch/kích hoạt thủ công → kiểm tra cổng phê duyệt → kiểm tra không có tác vụ khác → pin nguồn theo lần chạy (đã có B4) → chạy theo giới hạn → lưu quan sát gắn `source.kind = REAL` → báo cáo. Không tự chạy lúc khởi động. Mỗi lần chạy thật cần người vận hành bấm xác nhận và nhập lý do (vào audit).

## 5. SNMPv3 và credential
- Chỉ **SNMPv3 `authPriv`**, quyền **read-only** (view giới hạn các OID cần: ifTable/ifXTable, LLDP/FDB nếu được duyệt). Cấm SNMPv1/v2c và community mặc định (`public`/`private`); từ chối cấu hình dùng chúng.
- Thuật toán tối thiểu đề xuất: SHA-2 cho xác thực, AES-128 trở lên cho mã hoá (theo khả năng thiết bị; **cần khảo sát thiết bị thực tế**).
- Credential **không bao giờ** lưu plaintext trong cấu hình, kho JSON, log, báo cáo hay biến môi trường lâu dài. Phương án lưu mã hoá (**cần quyết định kiến trúc**): (a) Windows DPAPI theo tài khoản người dùng (không cần thêm khoá, gắn với tài khoản Windows, không chuyển sang máy khác được); (b) kho khoá của HĐH qua thư viện bên thứ ba (thêm phụ thuộc); (c) nhập mật khẩu mỗi phiên, chỉ giữ trong bộ nhớ. Khuyến nghị khởi đầu: (c) cho pilot, (a) cho vận hành.
- Bộ lọc log hiện có (`redact`) giữ nguyên làm lớp bảo vệ cuối; thêm test rò rỉ cho đường adapter thật trước khi bật.

## 6. Timeout, retry, rate limit, circuit breaker
| Cơ chế | Đề xuất (cần duyệt) |
|---|---|
| Timeout SNMP | 3 giây/yêu cầu, tối đa 1 lần thử lại |
| Giới hạn | ≤ 5 yêu cầu SNMP/giây/thiết bị; ≤ 1 phiên đồng thời/thiết bị |
| Circuit breaker | 3 lỗi liên tiếp trên một thiết bị → mở mạch, bỏ qua thiết bị 10 phút; ghi UNKNOWN + lý do; không lặp lại ngay |
| Trần chạy | Quá thời gian tối đa → dừng, kết quả PARTIAL |
Thiết bị lỗi không được làm hỏng toàn bộ lần chạy (đã có tinh thần PARTIAL ở B3/B4).

## 7. Audit log
Nhật ký chỉ-thêm (append-only), JSON dòng, mỗi dòng: thời gian, người vận hành (tài khoản Windows), hành động (bật mode, bắt đầu/dừng chạy, đổi subnet được duyệt, đổi giới hạn, dừng khẩn), tham số đã lọc, kết quả. Chuỗi băm (mỗi dòng chứa hash dòng trước) để phát hiện sửa. Không ghi credential. Lưu tách khỏi log kỹ thuật, không bị xoay vòng ghi đè; quyền ghi giới hạn.

## 8. Dừng khẩn cấp
(1) Nút "Dừng khẩn cấp" trên mọi màn hình khi mode thật đang chạy; (2) tệp cờ `STOP` trong thư mục dữ liệu được kiểm trước mỗi thăm dò (dừng được kể cả khi giao diện treo); (3) tự dừng khi vượt trần thời gian/lỗi; (4) sau dừng khẩn cấp, mode quay về NOT AVAILABLE cho đến khi xác nhận lại. Thời gian dừng mục tiêu: không gửi thêm thăm dò sau ≤ 1 giây (cần kiểm chứng bằng test).

## 9. Phân biệt dữ liệu thật và fixture
Mỗi quan sát/snapshot mang `source.kind ∈ {FIXTURE, REAL}`; kho dữ liệu **tách thư mục** `store_fixture/` và `store_real/`; không bao giờ gộp trong một snapshot; banner màu cố định "DEMO/FIXTURE" hoặc "DỮ LIỆU THẬT"; báo cáo xuất mang nhãn nguồn ở đầu tệp. Chế độ thật không đọc fixture và ngược lại.

## 10. Bảo vệ dữ liệu và lịch sử
Không ghi đè snapshot/báo cáo (đã có); sao lưu theo `tools/lnm_data_backup.py`; thư mục dữ liệu thật đặt ở vị trí có ACL giới hạn (chỉ tài khoản vận hành); báo cáo có địa chỉ IP/tên thiết bị là dữ liệu nội bộ; không gửi ra ngoài; thời hạn lưu cần Phòng CNTT quyết định.

## 11. Không tự thay đổi cấu hình thiết bị
Không có chức năng ghi lên switch/router. Cảnh báo chỉ để **thông tin**; không có "hành động khắc phục tự động". Mã adapter không có phương thức ghi; test tĩnh/động chặn SNMP SET, CLI cấu hình, thay đổi trạng thái cổng. Mọi hành động thay đổi thiết bị nằm ngoài LNM, do con người thực hiện qua quy trình thay đổi của bệnh viện.

## 12. Các quyết định còn mở (cần Technical Lead)
1. Cách thực hiện ICMP trên Windows và có cần Administrator hay không. 2. Phương án lưu credential (DPAPI/ phiên/ thư viện ngoài). 3. Danh sách subnet pilot và khung giờ. 4. Có LLDP/FDB nào được phép đọc (thiết bị thực tế). 5. Thời hạn lưu dữ liệu thật. 6. Xác nhận các giá trị giới hạn mục 3 và 6.

## 13. Lộ trình kiểm chứng (khi được phê duyệt riêng)
Lab cô lập với thiết bị mô phỏng → test an toàn (rate limit, circuit breaker, STOP, audit) → pilot một subnet không phục vụ lâm sàng, chỉ đọc, khung giờ thấp điểm → đánh giá → mới xét mở rộng. Không nằm trong B7.
