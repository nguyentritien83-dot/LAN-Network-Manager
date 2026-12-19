# B8.2 (DEV, 2026-12-17) - tren nen B7.9. KHONG phai ban phat hanh; CHUA nghiem thu; Windows NOT TESTED.
Nguon: chi thi Technical Lead 14-17/12/2026. Ban sao .bak_b8 / .bak_b8_1 / .bak_b8_2 giu tep goc (khong dua vao goi).
## B8 - sua ma (1 sai lech cu the so voi quy tac da chot)
- B2b Link Speed: LLDP ba trang thai. Truoc: thieu/null `lldp_neighbor` bi mac dinh thanh False (= "khong co neighbor") nen van gan toc do.
  Nay: thieu/null = UNKNOWN, ly do moi `LLDP_UNKNOWN`, khong gan toc do. `true/false` tuong minh giu nguyen (fixture hien co khong doi ket qua).
- Module moi ham thuan: topology/mac_events.py (MAC_MOVE/MAC_CONFLICT, nen trong nhom cong HIS), alerts/{center,sources}.py (Alert Center:
  NEW->ACKNOWLEDGED->RESOLVED, chong trung, bang chung bat buoc, che bi mat; muc do/nguong TAM). CHUA noi vao UI.
## B8.1 - Bang thong (Traffic Usage), CHI Demo/Fixture
- lnm/modules/bandwidth/{rates,service,source}.py: toc do bit/s tu hai lan doc bo dem byte (xu ly tran 32-bit, reset, vuot toc do lien ket,
  khoang thoi gian); gan thiet bi CHI khi Link Speed da gan thiet bi cho cong. Man hinh "Bang thong" + /api/bandwidth + fixtures/bandwidth_10_99_0_0_24.json.
- Nguon doc bo dem that tu switch (SNMPv3 chi doc): CHUA trien khai (SnmpCounterSource -> NotAvailable).
## B8.2 - Giam sat (ping thiet bi do nguoi dung chon)
- lnm/modules/monitor/{engine,pinger,service}.py (thuan, khong chay lenh) + lnm_ui/pinger.py (chay `ping` co dinh, khong shell, chi IP noi bo/loopback).
- Man hinh "Giam sat": them/xoa/tam tat thiet bi (router, switch, may chu HIS, PACS...), bat/dung, chu ky, thanh bao do + am thanh (WebAudio, bam "Bat am thanh"),
  nhat ky su co (gio mat, gio co lai, thoi gian keo dai), canh bao do tre cao bat thuong (NGHI loop/nghen, KHONG phai xac nhan), "Da biet" tat chuong.
  Du lieu luu o <data>/monitor.json. Mac dinh TAT. API: /api/monitor[/summary|/target|/target/delete|/target/toggle|/baseline/reset|/start|/stop|/ack|/params].
- Sua loi giao dien phat hien boi test trinh duyet: CSS `.alarm{display:flex}` de len thuoc tinh `hidden` (thanh bao khong an duoc) -> them `.alarm[hidden],.badge[hidden]{display:none}`.
- NGOAI LE CHINH SACH (can Technical Lead phe duyet): test_ui.py::test_ma_nguon_ui_khong_co_thu_vien_mang_hay_he_thong va
  test_b6_security_review.py::test_khong_endpoint_thuc_thi_lenh them `pinger.py` vao danh sach ngoai le (nhu lanview.py/speed.py o B7.8); rang buoc rieng o test_b8_monitor.py
  (chi import os/subprocess/typing/lnm; 1 loi goi runner; khong shell/os.system/Popen; IP luon duoc kiem tra).
## Test moi (162): tests/test_b8_{linkspeed_lldp,discovery_conformance,topology_conformance,alerts,bandwidth,monitor}.py + fixtures/b8/*.json + fixtures/bandwidth_*.json
## Cong cu: tools/lnm_exe_entry.py, tools/BUILD_EXE_WINDOWS.bat (dong goi .exe; CHUA duoc xay dung/kiem thu tren Windows).
## Khong thay doi: ban phat hanh B6/B7/B7.9, ipc_v2.

# CHANGELOG - lnm_proto_mvp (PROTOTYPE, khong phai ban chinh thuc)

## B1 - Application Foundation (chua duyet; cho quan tri vien xac nhan)
Tao moi hoan toan, khong sua va khong phu thuoc `ipc_v2`.

Da tao:
- `lnm/core/errors.py`, `config.py`, `logging_setup.py`, `registry.py`
- `lnm/storage/json_store.py`
- `config.example.json`, `tests/test_core.py`
- Thu muc rong de dung cho cac buoc sau: `lnm/modules/*`, `lnm/ui`, `fixtures`

Quyet dinh thiet ke can quan tri vien biet:
- `read_only=false` bi tu choi trong prototype.
- Module truy cap mang can ca `enabled=true` va `allow_network=true`; module chua khai bao luon tat.
- Cau hinh va kho JSON tu choi truong co ten nhay cam (password, secret, token, community, *_key...).
- Loc bi mat trong log dua tren mau chu; khong bat duoc moi bi mat dang van xuoi tu do.

Khong co: database, ket noi mang, Credential, thu vien cai them (chi thu vien chuan va pytest).

Hoan tac: xoa thu muc `lnm_proto_mvp`.

---

## Ghi nhan nghiem thu B1 (quan tri vien, 11/12/2026 14:16)

B1 - Application Foundation duoc nghiem thu: 52/52 pytest tren Linux. Gioi han da ghi nhan:
- Chua kiem thu tren Windows that.
- Bo loc bi mat trong log khong bat duoc moi bi mat dang van xuoi.
- Mot so ten truong JSON co the bi chan nham.
Ma nguon B1 giu nguyen trong B2 (da doi chieu SHA-256 truoc/sau).

## B2 - Network Discovery (duoc duyet 11/12/2026 18:46; CHO nghiem thu, chua tu tuyen bo dat)

Phien ban sao luu truoc khi sua: `CHANGELOG.md.bak_b1` (chi them vao cuoi tep nay).

Tao moi:
- `lnm/modules/subnets/subnets.py` (CIDR, loai tru, gioi han host, kho subnet)
- `lnm/modules/discovery/{models,adapters,history,classifier,scanner}.py`
- `lnm/modules/reports/discovery_report.py`
- `fixtures/discovery_scans_10_99_0_0_24.json`, `fixtures/discovery_subnets.json`
- `tests/test_subnets.py`, `tests/test_discovery.py`, `tests/test_history.py`, `tests/test_reports.py`

Quyet dinh / dien giai can quan tri vien biet:
- Tham so mac dinh cau hinh duoc: min_free_scans=5, min_free_days=3, recent_window_scans=5, history_keep=30, max_hosts_per_subnet=1024 (tinh tren IP host thuc te sau loai tru), max_probes_per_second=10.
- 5 trang thai: ACTIVE, LIKELY_IN_USE, POSSIBLY_FREE, UNKNOWN, EXCLUDED. Khong co trang thai "trong chac chan".
- POSSIBLY_FREE chi khi DONG THOI: >=5 lan quet hop le lien tiep, >=3 ngay lich khac nhau, VA khoang cach tu lan dau den lan cuoi >=72 gio. (Dien giai "3 ngay" = 72 gio troi qua; can quan tri vien xac nhan.)
- Ban ghi lich su hong cau truc (cidr sai, thoi gian khong mui gio/khong tang dan, scan_id trung, ket qua sai kieu/IP/bang chung...) khong dong gop bang chung; ban ghi khong khang dinh duoc vang mat (quet do, khong ARP, loi probe cua IP, thieu IP) cat chuoi.
- Bang chung "tung thay" khong duoc ghi thanh bang chung moi (khong tu nuoi).
- ARP bo dem/hostname la bang chung yeu (LIKELY_IN_USE, LOW). Giu moi MAC cua mot IP; >=2 MAC -> co IP_CONFLICT, khong chon MAC chinh.
- IPv4 only; subnet phai nam tron trong RFC 1918; toi da /30; loai tru ngoai dai host bi tu choi ca thao tac; trung CIDR, chong lan, trung ten (khong phan biet hoa thuong) bi tu choi.
- Quyen mang kiem soat THEO TUNG ADAPTER (can allow_network=true VA nam trong danh sach cho phep). Chi co FixtureAdapter (khong mo socket); khong co adapter ICMP/ARP that.
- Thoi gian quet bat buoc co mui gio. Lich su hong/khong doc duoc -> dung quet, khong ghi de.
- CSV vo hieu hoa cong thuc (= + - @ tab CR LF).

Gioi han da biet: chuoi POSSIBLY_FREE khong co tuoi toi da giua cac lan quet; chua kiem thu tren Windows va mang that; chua co adapter that.

Khong co: database, ket noi mang, Credential, thu vien cai them. Khong sua B1, `ipc_v2`.

Hoan tac B2: xoa cac tep "Tao moi" o tren va khoi phuc `CHANGELOG.md` tu `CHANGELOG.md.bak_b1`.

---

## Ghi nhan nghiem thu B2 (quan tri vien, 12/12/2026 13:38)

B2 - Network Discovery: DAT trong pham vi prototype (276/276 test; hoi quy B1 52/52). Chua xac nhan tuong thich Windows va do chinh xac tren mang that; chua co adapter ICMP/ARP that. Gioi han tuoi toi da cua chuoi lich su POSSIBLY_FREE duoc ghi nhan de xu ly o giai doan phu hop. Ma B2 giu nguyen trong B2b.

## B2b - Link Speed (dang lam theo yeu cau 12/12/2026 13:38; CHO nghiem thu, chua tu tuyen bo dat)

Sao luu truoc khi sua: `CHANGELOG.md.bak_b2` (chi them vao cuoi tep nay). KHONG sua B1, B2, `ipc_v2` (doi chieu SHA-256).

Tao moi:
- `lnm/modules/linkspeed/{models,adapters,attribution,service}.py`
- `lnm/modules/reports/linkspeed_report.py`
- `fixtures/linkspeed_10_99_0_0_24.json`
- `tests/test_linkspeed.py`

Tich hop voi B2 (khong sua B2): service doc ban ghi Discovery moi nhat qua `discovery_report.build_report` (chi doc), dung `AdapterPolicy`, `normalize_mac`, `parse_aware` cua B2 nhu thu vien. Kho rieng `linkspeed_<subnet_id>` trong JSON Store cua B1.

Tach Link Speed va Traffic Usage: Link Speed khong co byte/octet/rx/tx/% su dung; nguon co truong luu luong bi loai; ban ghi giu khoa cong (switch_id, port_ifindex) de Traffic Usage (kho rieng, sau nay) noi vao.

Quy tac gan toc do (tat ca phai dung): thiet bi co dung 1 MAC (MAC chi la khoa tra bang MAC; khong suy toc do tu IP/ARP/ping/MAC); bang MAC doc thanh cong; MAC thay tren dung 1 cong vai tro "access" (cong trunk/uplink/lag chi la xuat hien di ngang); cong chi co 1 MAC va khong co lang gieng LLDP (dieu kien can, khong phai bang chung tuyet doi la noi truc tiep); khong phai thiet bi trung gian da biet; cong up va do duoc toc do (ifHighSpeed uu tien; ifSpeed bao hoa 4294967295 khong dung). Vai tro cong chua ro -> Unknown. Agent (toc do NIC do OS bao cao, CHI thiet ke du lieu, khong co ma Agent) chi dung khi khong co du lieu switch (NO_SWITCH_DATA/MAC_TABLE_NOT_READ/MAC_NOT_FOUND); khong bao gio vuot qua uplink/trunk/LAG/nhieu MAC/trung gian.
Nhom: 10, 100, 1000, Khac (2500, 10000, bat ky gia tri khac; khong ep ve 1000), Unknown; tong nhom = tong thiet bi.
Ghi cho moi thiet bi: nguon, thoi diem quan sat, kieu gan, ly do Unknown (16 ly do), switch/cong, co (flags), last_known (chi tham khao).
Do cu: stale_after_minutes=15 (cau hinh duoc), tinh theo thoi diem XEM; STALE duoc danh dau, nhan "(cu)", dem rieng (stale_count, current_by_group); lich su khong bi xoa. history_keep=30.
Du lieu nguon: truong nhay cam (vd. community) -> tu choi ca nguon; khong co SNMP, Agent, ket noi mang that; adapter mang can allow_network=true VA nam trong danh sach cho phep.

Gioi han da biet: bang MAC cua mot switch loi trong khi switch khac doc duoc -> van co the gan (kem co PARTIAL_SWITCH_COVERAGE); vai tro cong (access/trunk/uplink/lag) va intermediate_macs la dau vao (chua co module tu suy ra, se thuoc B3/topology); chua co UI (chi du lieu: cot, loc, nhan ban do, thong ke); chua kiem thu tren Windows/mang/switch that; SNMPv3 authPriv chua thiet ke chi tiet (giai doan rieng duoc duyet).

Khong co: database, Credential, ket noi mang, SNMP, Agent, thu vien cai them.

Hoan tac B2b: xoa cac tep "Tao moi" va khoi phuc `CHANGELOG.md` tu `CHANGELOG.md.bak_b2`.

### B2b - chinh sua theo yeu cau quan tri vien (12/12/2026 13:46): PARTIAL_SWITCH_COVERAGE

Sao luu truoc khi sua: `CHANGELOG.md.bak_b2b` (ma nguon B2b truoc chinh sua duoc doi chieu bang SHA-256).
Thay doi quy tac (thay quy tac cu "van gan toc do kem co PARTIAL_SWITCH_COVERAGE"):
- Con switch THUOC pham vi lien quan chua doc thanh cong bang MAC (loi doc, du lieu hong cau truc, thoi diem tuong lai) -> thiet bi la Unknown, ly do MAC_TABLE_NOT_READ, kem co PARTIAL_SWITCH_COVERAGE neu co switch khac doc duoc. Chi gan toc do khi TOAN BO switch lien quan co du lieu MAC hop le va thiet bi xuat hien duy nhat tren mot cong access du dieu kien.
- Agent KHONG duoc dung de vuot qua dieu kien nay (MAC_TABLE_NOT_READ khong con thuoc tap cho phep Agent du phong).
- Pham vi: truong tuy chon `scope_cidrs` cua switch trong du lieu nguon (danh sach CIDR IPv4). Khong khai bao = lien quan toi moi subnet cua lan chay. Co khai bao = lien quan neu CHONG LAN voi subnet; switch ngoai pham vi bi bo qua (khong bat buoc doc thanh cong, cung khong dung de gan), duoc dem o `switch_scope.out_of_scope_ignored` trong anh chup. Switch hong cau truc: doc duoc scope thi dung scope, khong doc duoc thi coi la thuoc pham vi (an toan).
- Ly do IP_CONFLICT_MULTI_MAC / NO_MAC / INTERMEDIATE_DEVICE giu nguyen (khong phu thuoc vung phu).

File sua: `lnm/modules/linkspeed/{models,adapters,attribution,service}.py`, `tests/test_linkspeed.py`, `CHANGELOG.md`. Hai test cu bi thay vi mo ta quy tac cu (ghi chu trong test); them 24 test moi. Khong sua B1, B2, `ipc_v2`.
Gioi han: pham vi switch do du lieu nguon khai bao (chua co module topology tu suy ra - B3); nhanh MAC_NOT_FOUND-do-switch-loi trong `_from_switches` nay khong con duoc dung toi (giu lam lop bao ve).
Hoan tac: khoi phuc `CHANGELOG.md` tu `CHANGELOG.md.bak_b2b` va ma B2b ve ban truoc chinh sua.

---

## Ghi nhan nghiem thu B2b (quan tri vien, 12/12/2026 13:50)

B2b - Link Speed: DAT trong pham vi prototype (437/437 test PASS theo bao cao chinh sua). Hoi quy B1 va B2 dat. Quy tac PARTIAL_SWITCH_COVERAGE da chinh theo yeu cau.

Quyet dinh bo sung cua quan tri vien:
- NO_SWITCH_DATA: cho phep Agent du phong khi KHONG co switch nao thuoc pham vi lien quan, voi dieu kien du lieu Agent dap ung cac kiem tra hop le khac (khong dung Agent de vuot qua switch lien quan chua doc duoc, uplink/trunk/LAG, nhieu MAC, thiet bi trung gian). Hanh vi hien tai cua ma da dung nhu vay; khong can sua ma.

Chua xac nhan: tuong thich Windows, switch that, SNMP that. Chua co UI, Agent thuc te, ket noi mang that.
Phat trien tiep (B3, Luong A) chua bat dau; cho chi dao.
Sao luu truoc khi ghi muc nay: `CHANGELOG.md.bak_b2b_accept`. Khong sua ma B1, B2, B2b hay `ipc_v2` trong buoc nay.

---

## B3 - Topology Discovery (13/12/2026) - CHO NGHIEM THU

Chi thi: "CHI THI TRIEN KHAI B3 - TOPOLOGY DISCOVERY". Chi dung fixture; khong ket noi mang/switch that; khong database chinh thuc; khong Credential; khong SNMP/Agent; khong UI; khong phat hien loop thuc te.
Sao luu truoc khi sua: `CHANGELOG.md.bak_b2b_final` (luc bat dau B3), `CHANGELOG.md.bak_b3_end` (truoc muc nay). Khong sua ma B1, B2, B2b, `ipc_v2` (SHA-256 27 tep doi chieu baseline: 0 sai khac).

File TAO MOI:
- `lnm/modules/topology/{models,adapters,builder,loop_prep,roles_export,service}.py`
- `lnm/modules/reports/topology_report.py`
- `fixtures/topology_10_99_0_0_24.json`
- `tests/test_topology.py` (221 test)

Mo hinh: nut (SWITCH, ROUTER, INFRA_OTHER, ENDPOINT, UNMANAGED_SWITCH, DISCOVERED_DEVICE, UNKNOWN_BRANCH), lien ket (nguon/dich + cong, loai, bang chung co nguon+thoi diem, do tin cay HIGH/MEDIUM/LOW/NONE, trang thai CONFIRMED/LIKELY/INSUFFICIENT_EVIDENCE/CONFLICT/UNKNOWN, canh bao, mau thuan), cong (vai tro ACCESS/TRUNK/UPLINK/LAG/UNKNOWN + bang chung), nhom cong, dau cuoi, du lieu thieu, ghi chu do thi, `loop_assessment` luon NOT_EVALUATED.

Quyet dinh ky thuat quan trong:
- ACCESS can >=2 chi bao doc lap nhat quan (vlan_mode access + 1 MAC khong LLDP, LLDP va bang MAC doc OK) -> LIKELY/MEDIUM; CONFIRMED chi khi quan tri vien khai bao va khong bi bang chung phu dinh. 1 MAC / 1 chi bao -> UNKNOWN (+co ACCESS_SINGLE_INDICATOR_NOT_ENOUGH).
- UPLINK chi tu lien ket LLDP (huong chua xac dinh); TRUNK chi tu cau hinh switch (1 chi bao = LIKELY; cau hinh + nhieu VLAN = CONFIRMED); LAG chi khi switch bao cung lag_id tren >=2 cong. Nhieu MAC khong bao gio suy ra UPLINK/TRUNK.
- Lien ket LLDP: 2 chieu = CONFIRMED/HIGH; 1 chieu + bang MAC nhat quan = CONFIRMED/MEDIUM; 1 chieu don = LIKELY; nhieu hang xom tren 1 cong hoac reverse khong doc duoc = ha muc (LIKELY khong bao gio HIGH). MAC chassis thay khong LLDP = INSUFFICIENT_EVIDENCE. LLDP vs bang MAC / reverse LLDP lech cong = CONFLICT/LOW, luu mau thuan, khong tu chon, khong doi cong.
- Nhieu MAC tren cong khong khai bao -> nut UNKNOWN_BRANCH (khong tao switch gia). Switch khong quan ly chi khi quan tri vien khai bao phan doan. Thiet bi LLDP ngoai danh muc -> DISCOVERED_DEVICE. MAC chi thay phia sau lien ket -> UNPLACED_SEEN_ONLY_BEHIND_LINK (UNKNOWN). Cong dich khong phan giai duoc giu rong.
- Nhom cong HIS GE21+GE22: nhom do quan tri vien khai bao (ADMIN_DECLARED_PORT_GROUP, lag_confirmed_by_switch=false tru khi switch bao lag_id); MAC o ca 2 thanh vien/di chuyen giua 2 cong khong phai mau thuan, khong phai loop; khong suy luan LACP.
- MAC o >=2 don vi dau cuoi khac nhau = conflict MAC_ON_MULTIPLE_EDGE_UNITS (ghi ro KHONG phai bang chung loop). Chu trinh do thi chi la ghi chu cau truc REDUNDANT_PATH_OBSERVED.
- `loop_prep` (chi chuan bi du lieu, khong noi vao dich vu): tin hieu yeu khong bao gio ket luan; LOOP_CANDIDATE >=1 tin hieu manh; LOOP_CONFIRMED can >=2 loai manh doc lap + duong vat ly du; tin hieu do nhom cong admin giai thich hoac da cu khong tinh.
- Tich hop chi doc: Discovery (IP/hostname, dau cuoi khong quan sat duoc) va Link Speed (gan toc do len lien ket dau cuoi; lech cong = LINK_SPEED_PORT_MISMATCH). Kho B2/B2b khong bi ghi (co test so sanh byte).
- An toan: adapter mang bi chan boi AdapterPolicy; truong nhay cam bi tu choi; truong luu luong bi loai; luu theo `topology_<subnet_id>` bang JsonStore (khong database); thoi diem phai tang; lich su hong = khong ghi de.

Loi tim thay trong luc kiem thu va da sua (trong pham vi B3): (1) MAC chassis cua thiet bi o phia sau mot lien ket bi tao them lien ket giu nhom "mac only"; (2) `devices`/`switches` sai kieu (chuoi) khong bi tu choi; (3) lien ket LLDP gop 2 chieu quen ha muc do tin cay khi co nhieu hang xom (LIKELY/HIGH mau thuan).

Kiem thu: 221 test B3; toan bo 658 test PASS (B1 52 + B2 224 + B2b 161 + B3 221). Mutation: 31 dot bien tren quy tac then chot, 30 bi phat hien; con 1 (M03) la dot bien tuong duong do hai lop chan trung nhau - khi dot bien ca hai lop thi test phat hien.

Gioi han chua kiem chung: chua chay tren Windows/Python 3.9 that (chi kiem cu phap 3.9); khong co switch/LLDP/SNMP that; vai tro cong/nhom/phan doan phu thuoc khai bao nguon; UPLINK chua xac dinh huong; cac lien ket song song trong LAG co the bi danh dau REDUNDANT_PATH_OBSERVED; luu theo subnet_id du switch co the tro nhieu subnet; chua co UI; chua phat hien loop.
Hoan tac B3: xoa cac tep "TAO MOI" o tren va khoi phuc `CHANGELOG.md` tu `CHANGELOG.md.bak_b3_end`.

---

## Ghi nhan nghiem thu B3 (quan tri vien, 13/12/2026)

B3 - Topology Discovery: DAT (PASS) trong pham vi prototype, theo bao cao va bang chung da cung cap.

Ket qua duoc ghi nhan:
- B3: 221/221 test PASS.
- Hoi quy B1 + B2 + B2b: 437/437 test PASS.
- Toan du an: 658/658 test PASS.
- Mutation: 30/31 dot bien bi phat hien. Dot bien con song M03 (cho phep nhieu MAC khi suy ra ACCESS) duoc xac dinh la TUONG DUONG: hai lop chan trung nhau (dieu kien suy ra ACCESS va buoc ha vai tro khi co >=2 MAC); khi dot bien dong thoi ca hai lop thi test phat hien.
- Hash: 27 tep cu (B1/B2/B2b, fixture, test) va 15 tep `ipc_v2`: khong co sai khac theo ket qua da kiem tra.

Gioi han chua kiem chung (giu nguyen): Windows; Python 3.9 thuc te (moi kiem cu phap); switch that; LLDP/SNMP that; UI; Network Loop thuc te.

Ton tai can xu ly o giai doan phu hop:
1. Lien ket song song trong LAG co the bi danh dau REDUNDANT_PATH_OBSERVED.
2. Snapshot luu theo `subnet_id` trong khi switch co the thuoc nhieu subnet.
3. Can thong nhat co che quan tri khai bao vai tro port, port group va phan doan khi trien khai du lieu that.
4. `loop_prep` chua noi vao dich vu chinh (dung pham vi B3).

Trang thai: B1 DAT; B2 DAT; B2b DAT; B3 DAT; B4 chua bat dau; Luong A tiep tuc tam dung.
Sao luu truoc khi ghi muc nay: `CHANGELOG.md.bak_b3_accept`. Khong sua ma B3, B1, B2, B2b hay `ipc_v2`; khong chay lai test.

---

## B4 - Tich hop LAN Network Manager (13/12/2026) - CHO NGHIEM THU

Chi thi: "CHI THI TRIEN KHAI B4 - TICH HOP LAN NETWORK MANAGER". LUU Y: van ban chi thi bi cat o cuoi muc 5 (khong thay phan kiem thu/bao cao/diem dung); B4 duoc trien khai theo muc 1-5 va ap dung cau truc kiem thu, bao cao, diem dung nhu B3. Chi dung fixture; khong mang that; khong database chinh thuc; khong Credential; khong SNMP/Agent that; khong UI; khong phat hien loop.
Sao luu truoc khi sua: `CHANGELOG.md.bak_b4_start`. Khong sua ma B1, B2, B2b, B3, `ipc_v2` (SHA-256 36 tep baseline: 0 sai khac; ipc_v2 15 tep: 0 sai khac).

File TAO MOI:
- `lnm/modules/integration/{models,summaries,orchestrator}.py`
- `lnm/modules/reports/integrated_report.py`
- `tests/test_integration.py` (104 test)
File sua: chi `CHANGELOG.md`. Khong them fixture moi (dung lai fixture B2/B2b/B3).

Luong: Configuration -> Discovery -> Link Speed -> Topology -> Integrated Snapshot -> Reports. `IntegratedService(config, registry, store, discovery_adapter, speed_adapter, topology_adapter)` tai su dung DiscoveryScanner, LinkSpeedService, TopologyService; luu bang JsonStore khoa `integrated_<subnet_id>`; `run`, `get_snapshot(subnet_id, id|moi nhat)`, `list_snapshots`.

Quyet dinh ky thuat:
- Kiem tra dau vao truoc moi buoc: thoi diem co mui gio va tang; read_only; module `integration` bat va it nhat mot module nguon bat; adapter mang bi chan (AdapterPolicy) TRUOC khi chay buoc nao; lich su tich hop hong -> dung, khong ghi de. Module nguon tat -> buoc SKIPPED (MODULE_DISABLED).
- Trang thai buoc: SUCCESS / PARTIAL (chay xong nhung co van de nguon, Discovery khong day du/loi probe/thoi diem tuong lai, switch chua doc bang MAC, Topology dung Discovery hoac Link Speed cua lan chay khac) / FAILED / SKIPPED. Tong the: COMPLETE (ca 3 buoc SUCCESS), PARTIAL (it nhat 1 buoc co ket qua), FAILED (khong buoc nao co ket qua; van ghi snapshot de co lich su loi).
- Loi mot buoc khong lam mat ket qua buoc khac. Link Speed phu thuoc Discovery cua CHINH lan chay (Discovery loi -> Link Speed SKIPPED, khong dung quet cu). Topology khong phu thuoc; neu B3 doc Discovery/Link Speed cu trong kho thi co canh bao + PARTIAL (khong sua B3).
- Ban ghi hop nhat (unified_devices): ghep Link Speed theo IP, Topology theo MAC CHI KHI IP co dung 1 MAC; khong ghep neu 0 hoac nhieu MAC; khong suy toc do/vi tri. Cross-check chi tao co (SPEED_ASSIGNED_BUT_TOPOLOGY_NOT_ATTACHED, LINKSPEED_TOPOLOGY_PORT_MISMATCH), KHONG sua ket qua module nao. UNKNOWN/CONFLICT/INSUFFICIENT_EVIDENCE giu nguyen; MAC_TABLE_NOT_READ/PARTIAL_SWITCH_COVERAGE di nguyen qua tich hop.
- Snapshot giu nguyen ket qua nguon (rows Discovery, devices Link Speed, ban ghi Topology day du) + source_ref + id; data_quality chi DEM va tinh do cu luc tao (canh bao INPUT_STALE_AT_CREATION, khong doi trang thai). loop_assessment luon NOT_EVALUATED. Nhom HIS GE21+GE22 (nhom admin, khong LAG, khong mau thuan) duoc bao toan.
- Bao cao: JSON, CSV (devices/steps/issues, chong cong thuc), xuat nguyen tu; do cu tinh theo thoi diem xem; validate cau truc va truy vet (overall khop module_status, toc do khop Link Speed nguon, link_id ton tai trong Topology, loop NOT_EVALUATED, buoc FAILED/SKIPPED khong co ket qua va phai co ly do/loi).

Kiem thu: 104 test B4; toan du an 762/762 PASS (B1 52 + B2 224 + B2b 161 = 437; B3 221; B4 104). Hoi quy B1+B2+B2b 437/437, B3 221/221. Mutation: 32 dot bien tren quy tac tich hop (thu tu/phu thuoc buoc, tong the, chan mang, thoi diem, co cross-check, ghep MAC, validate bao cao, loop, lich su, canh bao...), 32/32 bi phat hien; dot dau co 3 con song (1 tuong duong ve ket qua - bo loc truong nhay cam trung voi tu choi khoa la; 2 lo hong test) da bo sung test.

Gioi han chua kiem chung: Windows va Python 3.9 thuc te (moi kiem cu phap 3.9); switch/LLDP/SNMP that; UI; Network Loop thuc te; Agent that. Mot snapshot tich hop = mot subnet (chua gop nhieu subnet); luu theo subnet_id trong khi switch co the thuoc nhieu subnet (ton tai tu B3); Topology doc Discovery/Link Speed moi nhat trong kho (khong ghim id) - B4 chi phat hien va canh bao.
Hoan tac B4: xoa cac tep "TAO MOI" o tren va khoi phuc `CHANGELOG.md` tu `CHANGELOG.md.bak_b4_start`.

## B4 - Hoan thien (ghim nguon theo lan chay + tich hop nhieu subnet) - CHO NGHIEM THU
Trang thai: bao cao cho quan tri vien nghiem thu; KHONG tu tuyen bo nghiem thu. Khong sang B5, khong UI, khong Luong A.
Sao luu truoc khi sua: CHANGELOG.md.bak_b4_fix, integration_models.py.bak_b4_fix, integration_summaries.py.bak_b4_fix,
  integration_orchestrator.py.bak_b4_fix, reports_integrated_report.py.bak_b4_fix, tests_test_integration.py.bak_b4_fix.
File thay doi (chi lop B4; B1/B2/B2b/B3 va ipc_v2 KHONG sua, hash khop):
 - lnm/modules/integration/models.py: schema 1.1 (van doc 1.0), schema multi 1.0, multi_overall_from, SUBNET_RUN_VALUES.
 - lnm/modules/integration/orchestrator.py: PinnedStore (kho 'nhin ghim'), buoc Topology ghim dung ban ghi Discovery/Link Speed
   cua lan chay (PIN_SOURCE_NOT_FOUND, PIN_VIOLATION -> FAILED), thieu nguon -> PARTIAL + ly do *_NOT_AVAILABLE_FOR_THIS_RUN,
   source_ids trong snapshot, run_multi/list_multi_snapshots/get_multi_snapshot. Bo logic canh bao TOPOLOGY_USED_*_FROM_OTHER_RUN.
 - lnm/modules/integration/summaries.py: build_global (danh tinh hop nhat theo MAC, quan he thiet bi-subnet-switch-port,
   switch_subnets/subnet_switches chi tu vi tri DA GAN, pham vi quet != pham vi topology, shared_topology, CONFLICT/UNKNOWN giu nguyen).
 - lnm/modules/reports/integrated_report.py: validate (source_ids), validate_multi, build_multi_report, to_multi_csv, export_multi.
 - tests/test_integration.py: cap nhat 5 test theo hanh vi moi (104 test). tests/test_integration_multi.py: MOI, 80 test.
Ghi chu ky thuat: truong dung 'device_ref' (khong 'device_key') vi JsonStore tu choi khoa nhay cam.
Ket qua: B1 52 + B2 (86+...) + B2b 161 + B3 221 + B4 104+80; toan bo 842/842 PASS. Mutation hai nhom quy tac: 31 dot bien,
  28 bi phat hien ngay, 3 song sot (P07, P13, N13) -> them 3 test -> 31/31 bi phat hien. Hash 36 file cu: 0 lech; ipc_v2: 0 lech.
Gioi han chua kiem chung: Windows that, Python 3.9 that (chi kiem cu phap), switch/LLDP/SNMP that, Agent that, UI, loop that;
  nhieu subnet chi kiem thu bang fixture suy ra tu fixture co san; Topology chay moi subnet lap lai viec tinh cau truc;
  snapshot tung subnet luu them ben canh snapshot nhieu subnet.
Hoan tac: khoi phuc cac file .bak_b4_fix o tren va xoa tests/test_integration_multi.py.

## B5 - Tuong thich Windows & gia co nen tang - CHO NGHIEM THU (de xuat PARTIAL)
Khong tu tuyen bo nghiem thu. Khong UI, khong mang that, khong Luong A, khong dong vao ipc_v2.
Sao luu truoc khi sua: CHANGELOG.md.bak_b5_start, lnm_storage_json_store.py.bak_b5, lnm_core_config.py.bak_b5,
  lnm_modules_{discovery,linkspeed,topology}_adapters.py.bak_b5, lnm_core_logging_setup.py.bak_b5 (tai tao tu ban sua nguoc, da doi chieu hash goc khop).
Moi truong da kiem tra THAT: Linux x86_64 (may kiem thu), CPython 3.9.25, 3.11.18, 3.12.3, 3.13.18. Windows: KHONG co => NOT TESTED.
Loi phat hien va xu ly (moi loi co test tai hien truoc khi sua: 22 test that bai -> dat sau khi sua):
 1. UTF-8 co BOM (Notepad Windows) bi coi la tep hong -> doc bang utf-8-sig: json_store (read, restore), core/config, 3 adapter fixture.
 2. Ten kho trung ten thiet bi Windows (con, nul, com1...) -> JsonStore tu choi.
 3. Windows khong phan biet hoa/thuong -> duong dan tep luon chu thuong (ten da chu thuong khong doi).
 4. Dong ho tho lam trung moc ban sao luu -> mat ban sao luu: them so thu tu tang dan (_001...), khong ghi de, giu dung thu tu cat bo.
 5. Tep dich bi khoa tam thoi (PermissionError): thu lai toi da 5 lan voi os.replace (chi PermissionError); that bai -> StorageError, tep goc nguyen ven. (Kiem thu bang MO PHONG, khong phai khoa that cua Windows.)
 6. Console ma hoa han che (cp1252...) lam logging nem UnicodeEncodeError -> SafeStreamHandler thay ky tu loi.
File thay doi: lnm/storage/json_store.py, lnm/core/config.py, lnm/core/logging_setup.py, lnm/modules/{discovery,linkspeed,topology}/adapters.py (chi doi encoding utf-8-sig).
File moi: tests/test_platform.py (49 test, 1 bo qua do chay bang root), tools/platform_probe.py, DEPLOY_WINDOWS.md.
Ket qua: 890 passed + 1 skipped tren Python 3.9.25, 3.11.18, 3.12.3, 3.13.18 (Linux). Mutation phan sua: 16/16 bi phat hien.
Hash: 6 file nguon tren thay doi co chu dich; cac file B1-B4 con lai (36 file) + test cu: khop; ipc_v2: 0 lech.
Chua kiem chung: Windows 10/11/Server 2016+, Python 3.9 tren Windows, khoa tep that, ACL, MAX_PATH, CSV mo bang Excel (xem DEPLOY_WINDOWS.md muc 6).
Hoan tac: khoi phuc cac tep .bak_b5 ve vi tri cu, xoa tests/test_platform.py, tools/, DEPLOY_WINDOWS.md.

## B5 - Windows VM: khao sat moi truong (KHONG tao duoc VM) - B5 van PARTIAL
Ket qua khao sat that trong moi truong lam viec: khong co /dev/kvm, CPU khong lo ra vmx/svm (nen tang dang la VM, khong long ghep duoc), khong co
qemu/VirtualBox/VMware/Hyper-V/libvirt, khong co Wine, chi co docker (container Linux, KHONG chay duoc Windows), khong co ISO/VHD Windows nao san co,
mang bi gioi han theo danh sach cho phep. => Khong the tao/chay Windows VM o day. Khong tai ISO khong ro nguon; khong dung Wine thay Windows.
Da chuan bi (chua chay tren Windows, chi kiem tra o Linux la BO QUA dung): tests/test_windows_real.py (khoa tep bang tien trinh thu hai that, ten thiet bi, hoa/thuong,
BOM, tien trinh chet giua luc ghi, ACL that bang icacls chi khi LNM_VM_ACL_TESTS=1), tools/run_windows_vm_tests.ps1 (tao venv, cai pytest, probe, pytest, ghi hash/moi truong vao results\).
Hoi quy Linux: 890 passed, 9 skipped (Windows-only). Khong sua ma nguon chuong trinh; B5 giu PARTIAL; Windows 10/11/Server: NOT TESTED.
Sao luu: CHANGELOG.md.bak_b5_vm. Hoan tac: xoa tests/test_windows_real.py va tools/run_windows_vm_tests.ps1.

## B5 - Goi kiem thu Windows (ra soat tinh lan cuoi) - B5 GIU PARTIAL
Quyet dinh: dung no luc tao VM long nhau; khong dung Wine/Docker Linux thay Windows. B5 = PARTIAL. Khong sua ma nguon chuong trinh.
Sao luu truoc khi sua: CHANGELOG.md.bak_b5_pkg, run_windows_vm_tests.ps1.bak_b5_pkg, test_windows_real.py.bak_b5_pkg, DEPLOY_WINDOWS.md.bak_b5_pkg.
Loi ro rang phat hien khi ra soat tinh va da sua:
 - ps1: $ErrorActionPreference="Stop" lam stderr cua lenh goc (pip/pytest) dung script tren PowerShell 5.1 -> doi Continue + tu kiem tra $LASTEXITCODE.
 - ps1: khong tra ma thoat khi test that bai -> ma thoat 0/1/2/3 ro rang (xem DEPLOY_WINDOWS.md muc 8); ket qua luon ghi vao -ResultsDir.
 - ps1: -WithAcl co the chay tren may khong phai may ao -> tu choi (ma 2) neu Win32_ComputerSystem khong nhan ra la may ao; bien LNM_VM_ACL_TESTS chi dat luc chay pytest roi xoa.
 - ps1: them -ResultsDir, -OfflineWheelDir (khong dung mang), kiem tra phien ban Python/venv/pytest, hash gom ca *.ps1, ghi machine_/summary_/pip_.
 - test_windows_real.py: quyen icacls dung hon (WD,AD); thoi gian giu khoa 0.15s de khong sat ngat thu lai (~0.4s); doi ten test cho dung noi dung.
 - DEPLOY_WINDOWS.md muc 8: viet lai thanh goi huong dan day du, ghi ro script CHUA tung chay tren Windows; kiem tra tham so ps1 <-> tai lieu nhat quan.
Kiem tra da lam (chi tinh): cu phap Python 3.9 cua test; can bang ngoac/nhay cua ps1; ten tham so khop tai lieu; ma thoat 0-3 khop. PowerShell KHONG co o day nen KHONG chay thu.
Hoi quy Linux sau thay doi: xem dong ket qua duoi (890 passed, 9 skipped).

## B5 - CHOT GIAI DOAN: PARTIAL
Da xac nhan goi kiem thu Windows, sao luu, ipc_v2 (0 lech), hash moc B5_FINAL_HASH.txt; bao cao B5_FINAL_STATUS.md. PowerShell script CHUA duoc thuc thi tren Windows. Khong sua ma nguon. Dung B5.

## B6 - MVP UI (Demo/Fixture) - chua nghiem thu
Sao luu truoc khi sua: CHANGELOG.md.bak_b6_start, DEPLOY_WINDOWS.md.bak_b6_start. Baseline hash: B6_BASELINE_HASH.txt.
Tao moi: lnm_ui/ (__init__, __main__, app_core, views, server, static/index.html, style.css, app.js), tests/test_ui.py, run_lnm.bat, README_B6.txt, tools/build_portable_zip.py, B6_IMPLEMENTATION_REPORT.md, B6_TEST_REPORT.md.
Sua: DEPLOY_WINDOWS.md (them muc 9 chay giao dien), CHANGELOG.md (muc nay). Khong sua ma nguon B1-B5 (lnm/**), khong sua ipc_v2.
UI la ung dung web cuc bo (http.server stdlib, chi 127.0.0.1), goi truc tiep IntegratedService.run/run_multi cua B4; chi che do Demo/Fixture; Operational = NOT AVAILABLE. Khong them dependency.
Hoan tac: xoa lnm_ui/, tests/test_ui.py, run_lnm.bat, README_B6.txt, tools/build_portable_zip.py, B6_*.md; khoi phuc CHANGELOG.md va DEPLOY_WINDOWS.md tu *.bak_b6_start.
GIOI HAN: run_lnm.bat va giao dien CHUA tung chay tren Windows (NOT TESTED). Khong tao installer; chi co goi zip portable.
Hoi quy: Python 3.9.25: 941 passed, 14 skipped; 3.11/3.12 tuong tu; 3.13: 946 passed, 9 skipped (skip = test chi Windows va test trinh duyet khi thieu playwright). Mutation UI: 20/22 KILLED, 2 tuong duong (U05/U06).

## B6 - KHOA B6 VA BAN GIAO CHAY THU
Trang thai: B6 UI MVP ACCEPTED WITH CONDITIONS; Demo/Fixture ACCEPTED; Windows runtime NOT TESTED; Real network NOT TESTED; Operational mode NOT AVAILABLE.
Sao luu: CHANGELOG.md.bak_b6_handover, lnm_ui/server.py.bak_b6_handover, tools/build_portable_zip.py.bak_b6_handover.
Sua duy nhat 1 loi nho co bang chung: lnm_ui/server.py log_message khong ghi chuoi truy van URL (gia tri ma hoa phan tram lot qua bo loc bi mat). Them tests/test_b6_security_review.py (25 test), B6_HANDOVER_REPORT.md, B6_PACKAGE_HASH.txt. build_portable_zip.py chi them bao cao ban giao vao danh sach.
Xac minh SHA256 goi cu c6ec26d6... khop (luu thanh dist/LNM_B6_portable_original.zip); goi moi dist/LNM_B6_portable.zip (hash trong B6_PACKAGE_HASH.txt).
Hoan tac: chep cac file .bak_b6_handover de len file goc, xoa tests/test_b6_security_review.py.
Hoi quy: py3.9.25 966 passed/14 skipped; py3.13 971 passed/9 skipped. Khong sua ipc_v2, khong sua 6 file nguon B5.

## B7 - Windows pilot & operational readiness (chuan bi) - Windows runtime NOT TESTED
Baseline: B7_BASELINE_HASH.txt (goi B6 6c94ef05... da xac minh khop). Sao luu: *.bak_b7_start (server.py, __main__.py, app_core.py, run_lnm.bat, CHANGELOG.md, DEPLOY_WINDOWS.md, build_portable_zip.py, run_windows_vm_tests.ps1), tests/test_ui.py.bak_b7, tests/test_b6_security_review.py.bak_b7.
Loi co test tai hien (6 test FAIL tren ma cu, PASS sau sua):
 1. Cong ban: serve() nem OSError khong bat -> Traceback, ctl khong dong. Sua: __main__ bat OSError, in thong bao gon, ma thoat 4.
 2. snapshot_id co do phan giai 1 giay: chay 1 subnet roi nhieu subnet trong cung giay -> snapshot nhieu subnet bao hong (khong khop anh chup con). Sua o lop UI (app_core._run_job, chi khi dung dong ho that): doi sang giay moi truoc khi chay. KHONG sua lnm/** (diem yeu nam o B4: id trung trong cung giay; ghi nhan).
 3. report_path: commonpath nem ValueError (khac o dia Windows) -> HTTP 500. Sua: bat ValueError -> 400.
 4. Windows: SO_REUSEADDR cho phep nhieu tien trinh cung bind mot cong. Sua: server_bind dung SO_EXCLUSIVEADDRUSE khi Windows (bang chung tinh + mo phong; can xac nhan tren Windows that).
 Them: run_lnm.bat (LNM_NO_BROWSER, LNM_NONINTERACTIVE, ma thoat), tools/lnm_data_backup.py (sao luu/phuc hoi, khong ghi de, chong zip-slip), tools/b7_e2e_smoke.py, tools/run_b7_windows_tests.ps1 (CHUA chay tren Windows), tests/test_b7_pilot.py (16 test), B7_*.md, DEPLOY_WINDOWS.md muc 10.
 Dieu chinh test da chap nhan (minh bach): tests/test_ui.py va tests/test_b6_security_review.py duoc noi ngoai le HEP cho dung 3 dong socket trong server.py (import + SO_EXCLUSIVEADDRUSE); moi cach dung socket khac van bi chan.
 Rui ro da danh gia: symlink (ghi nhan hanh vi, khong sua: khong co chuc nang tao lien ket, nguoi ghi duoc thu muc du lieu da doc duoc tep) va commonpath khac o dia (da sua o muc 3).
Hoan tac: chep cac tep *.bak_b7_start de len tep goc; xoa tests/test_b7_pilot.py, tools/lnm_data_backup.py, tools/b7_e2e_smoke.py, tools/run_b7_windows_tests.ps1, B7_*.md.
Hoi quy: py3.9.25/3.11/3.12: 982 passed, 14 skipped; py3.13: 987 passed, 9 skipped. Khong sua ipc_v2, 6 file nguon B5, lnm/**.

## B7 - Bo chay pilot mot lenh (them, KHONG nam trong goi LNM_B7_portable.zip da phat hanh)
Them tools/START_B7_WINDOWS_PILOT.ps1 va START_B7_WINDOWS_PILOT.cmd: tu tim ZIP dung SHA256 6db83843..., giai nen vao %USERPROFILE%\LNM_B7_Pilot\run_<thoi gian>, tu tim run_lnm.bat, kiem file can thiet + SHA256SUMS, goi run_b7_windows_tests.ps1, gom ket qua vao results_b7. Phat hanh rieng, goi B7 (6db83843...) KHONG doi. Script CHUA tung chay tren Windows (khong co PowerShell o moi truong phat trien): NOT TESTED. Khong sua ma nguon lnm/lnm_ui.

## B7 - Sua bo chay pilot v2 (loi that tren Windows 11 build 26200, PowerShell 5.1.26100.7920)
Loi: START_B7_WINDOWS_PILOT.ps1 (v1, sha 5c3b2400...) doi hoi lnm\__init__.py nhung lnm la namespace package (khong co tep nay) -> dung "Thieu file can thiet" (ma 3) du goi day du. Test tai hien: tests/test_b7_launcher.py (FAIL tren v1, PASS tren v2). Sua: thay bang lnm\core\config.py. Sao luu: tools/START_B7_WINDOWS_PILOT.ps1.bak_launcher_v1. v2 sha eeaf5cc6.... Goi LNM_B7_portable.zip (6db83843...) KHONG doi.

## B7.1 - Sua cong cu kiem thu Windows Pilot (CHI cong cu, KHONG sua ung dung)
Nguon: ket qua Windows that (pilot 2026-12-14) + Quyet dinh Technical Lead "Duyet B7.1".
 1. W08: Start-Process ExitCode rong tren PowerShell 5.1 -> giu handle ($null = $p.Handle); them b7_e2e_smoke.py --shutdown-only (chi lay token + POST /api/shutdown; truoc day --shutdown chay lai toan bo luong va chet KeyError 'status' o E04 tren du lieu da co). PASS chi khi ma thoat = 0 + cong bind that la FREE + khong con tien trinh lnm_ui.
 2. W10: chi chay khi cong 18765 FREE (kiem bang bind that: tools/b7_port_check.py); xac minh data_dir cua ung dung = restore_check; phan biet CONG CON BI CHIEM / TIEN TRINH CON TON TAI / LOI CONG CU. Sua loi PASS gia lan truoc (ung dung moi thoat ma 4 vi cong con bi giu).
 3. W03: tools/b7_classify_pytest.py - 2 test duyet thu muc (etc/passwd) bi cat ket noi (WinError 10053) duoc ghi INCONCLUSIVE - ENVIRONMENT INTERFERENCE neu dung 2 id da biet VA loi la ngat ket noi; moi that bai khac = FAIL. Khong sua chuoi test, khong sua co che chan traversal.
 4. W11 giu PASS WITH LIMITATION (chua co bang chung nhom tai khoan); W12 tu dong trong tien trinh con voi PATH tam thoi (khoi phuc trong finally, khong doi PATH he thong); W13 checklist tay B7_1_UI_CHECKLIST.md.
Them: tools/b7_port_check.py, tools/b7_classify_pytest.py, tests/test_b7_1_tools.py (12 test), tests/data_b7_1/ (trich doan that tu Windows), B7_1_UI_CHECKLIST.md, B7_1_HANDOVER.md, tools/START_B7_1_WINDOWS_PILOT.ps1/.cmd (phat hanh rieng, ngoai goi).
Sua: tools/b7_e2e_smoke.py, tools/run_b7_windows_tests.ps1, tools/build_portable_zip.py, CHANGELOG.md, B7_RUNBOOK.md. Sao luu: *.bak_b7_1.
Khong doi: lnm/**, lnm_ui/**, B1-B6, ipc_v2, dist/LNM_B7_portable.zip (6db83843...), cac goi B6. PowerShell CHUA chay tren Windows sau khi sua (chi kiem tra tinh): NOT TESTED cho den khi co ket qua that.
Hoan tac: chep *.bak_b7_1 de len tep goc; xoa tep moi liet ke o tren; goi B7 goc con nguyen.

## B7.3 - Sua nhanh tu choi POST (phuong an A, Technical Lead duyet)
Nguyen nhan (B7.2, Windows that): may chu tra 403 roi dong truoc khi than toi -> Windows loai phan hoi (WinError 10053).
Sua (chi lnm_ui/server.py): _reject() = phan hoi + Connection: close + shutdown chieu ghi + doc bo than co gioi han (DRAIN_MAX 64KB, DRAIN_TIMEOUT 2 s tong); _read_body() han muc BODY_TIMEOUT 10 s -> 408; _content_length() nghiem ngat (Transfer-Encoding / Content-Length lap, am, khong phai so -> khong doc than).
Khong doi: GET, xac thuc, MAX_BODY, lnm/**, B1-B6. Them tests/test_b7_3_post_reject.py (19 test; 6 that bai truoc khi sua). tools/b7_2_repro.py: do dung cong nguon luc nhan ket noi; tim ban giai nen B7.3 moi nhat.
Sao luu: lnm_ui/server.py.bak_b7_3, CHANGELOG.md.bak_b7_3, tools/b7_2_repro.py.bak_b7_3. Rollback: chep server.py.bak_b7_3 de len server.py.
Hoi quy Linux: py3.9/3.11/3.12 = 1015 passed, 14 skipped; py3.13 = 1020 passed, 9 skipped. Windows: NOT TESTED.

---

## B7.5 - Cap nhat phan loai W03, chon Python cua run_lnm.bat, backlog (2026-12-16)
Theo chi thi Technical Lead B7.5. KHONG sua ma ung dung (`lnm/`, `lnm_ui/`), KHONG sua test cu, KHONG doi dinh dang CSV/JSON xuat.
- `tools/b7_classify_pytest.py`: KNOWN_ENV mo rong tu 2 len DUNG 4 test GET traversal (ID chinh xac), moi test co chu ky rieng; them khoa `raw` (so lieu pytest goc) va `classified`; khop tieu de khoi loi chinh xac. Ban sao luu `tools/b7_classify_pytest.py.bak_b7_5`.
- `run_lnm.bat`: khong con dung `py -3`; chon `py -3.13` > `-3.12` > `-3.11` > `-3.9`, fallback `python` chi khi la 3.9/3.11/3.12/3.13; tat tu-cai-dat cua Python Install Manager (`PYTHON_MANAGER_AUTOMATIC_INSTALL=0`); khong tim thay -> huong dan + ma thoat 3. Phan khoi chay khong doi. Ban sao luu `run_lnm.bat.bak_b7_5`. **Chua chay tren Windows that** (xem `tools/b7_5_launcher_selftest.py`).
- Test moi: `tests/test_b7_5_classifier_policy.py`, `tests/test_b7_5_launcher.py` (+ du lieu `tests/data_b7_5/`). Cong cu moi: `tools/b7_5_launcher_selftest.py`.
- Tai lieu: `B7_5_TECHNICAL_REPORT.md`, `B7_BACKLOG.md` (BL-01 loi hien thi 3 duong dan; BL-02 race TestShutdown; BL-03 Python 3.14/3.15), `B7_4_WINDOWS_PILOT_REPORT.md`; phu luc B7.5 trong `B7_WINDOWS_PILOT_FINAL_REPORT.md`.
- W13: PASS WITH LIMITATION. B7 van PARTIAL.
Hoan tac: khoi phuc cac tep `.bak_b7_5` (run_lnm.bat, tools/b7_classify_pytest.py, CHANGELOG.md, DEPLOY_WINDOWS.md, tools/build_portable_zip.py, B7_WINDOWS_PILOT_FINAL_REPORT.md) va xoa tep moi liet ke o tren.


## B7.6 - Sua BL-01, BL-02 (2026-12-16)
- BL-01: `lnm_ui/static/app.js` - moi duong dan tep vua xuat nam tren mot dong rieng. Khong doi noi dung/dinh dang CSV/JSON.
- BL-02: `tests/test_ui.py` - TestShutdown cho co toi da 5 s. Giu thu tu trong server.py (gui phan hoi roi moi dat co) de ung dung khong thoat truoc khi phan hoi duoc gui.
- Them `tests/test_b7_6_export_list.py`. Chi kiem tra tren Linux; Windows: NOT TESTED. B7 van PARTIAL.
- Hoan tac: khoi phuc cac tep `.bak_b7_6`, xoa test moi.

## B7.7 - Ho tro Python 3.14 trong launcher (2026-12-16)
- `run_lnm.bat`: them 3.14 vao cuoi thu tu chon; 3.15 van khong duoc chon.
- Selftest: sua `python.cmd` gia; 11 kich ban. Bo phan loai pytest them `needs_verification`. Them `tools/b7_6_hosts_probe.py`.
- Khong doi `lnm/`, `lnm_ui/`. Rollback: dung goi B7.6.

## B7.8 - Man "Mang that" (2026-12-17)
- Them `lnm_ui/lanview.py`: doc `arp -a`, hoi ten tung IP khi bam nut; ghi chu theo MAC; bao thiet bi moi, doi IP, khong nhan DHCP; xuat CSV.
- Hai test an toan cu them ngoai le cho rieng lanview.py; rang buoc moi o tests/test_lanview.py.
- Chua chay tren Windows. Khong nam trong bang chung nghiem thu B7.7. Rollback: dung B7.7.

## B7.9 - Do toc do may nay (2026-12-17)
- Them `lnm_ui/speed.py` va nut trong man "Mang that": toc do lien ket, luu luong 3 giay (PowerShell Get-NetAdapter, lenh co dinh).
- Test an toan them ngoai le cho speed.py. Chua chay tren Windows. Rollback: dung B7.8.

# B8.3 / B8.4 (DEV, 2026-12-18)
- B8.3: giao diện làm lại (CSS/HTML); bo dong goi LNM_B8.exe (thu muc) - xem EXE_B8_GUIDE_VI.md.
- B8.4: canh bao ra dien thoai qua Telegram (mac dinh TAT) - xem NOTIFY_GUIDE_VI.md, B8_4_NOTIFY_REPORT.md.
