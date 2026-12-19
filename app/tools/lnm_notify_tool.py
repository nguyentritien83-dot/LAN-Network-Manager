"""Cong cu thong bao dien thoai (Telegram). Chay: LNM_B8.exe notify <lenh>   hoac   python tools/lnm_notify_tool.py <lenh>
  setup      nhap token (an, getpass) + chon nhom nhan; token bao ve DPAPI; KHONG bat thong bao
  find-chat  liet ke nhom/chat bot nhin thay (id, loai, ten) de lay chat_id (khong in noi dung tin nhan)
  status | enable | disable | remove | test | check-logs
Token KHONG bao gio duoc in ra, ghi vao cau hinh, nhat ky hay tham so dong lenh."""
from __future__ import annotations

import argparse
import getpass
import os
import re
import sys

ROOT = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lnm_notify import config as C        # noqa: E402
from lnm_notify import controller as K    # noqa: E402
from lnm_notify import message as M      # noqa: E402
from lnm_notify import telegram as T     # noqa: E402


def default_data_dir() -> str:
    env = os.environ.get("LNM_DATA_DIR")
    if env:
        return os.path.abspath(env)
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "LNM", "data")


def _cfg(d):
    return C.load_config(d) or dict(C.DEFAULTS)


def cmd_setup(d: str, api_base=None) -> int:
    print("Token bot Telegram được nhập ẨN, bảo vệ bằng DPAPI (chỉ tài khoản Windows này đọc được). Không dán token vào chat/email.")
    tok = getpass.getpass("Token bot (dạng 123456789:AA...): ").strip()
    try:
        K.store_token(d, tok)
    except (C.NotifyConfigError, Exception) as e:      # noqa: BLE001
        print("Không lưu được token: %s" % (e if isinstance(e, C.NotifyConfigError) else type(e).__name__))
        return 2
    print("Đã lưu token (DPAPI).")
    kw = {"api_base": api_base} if api_base else {}
    ok, err, chats = T.find_chats(tok, **kw)
    if ok and chats:
        print("Bot đang thấy các chat sau (hãy chắc chắn đã thêm bot vào nhóm và gửi 1 tin vào nhóm):")
        for c in chats:
            print("  %-16s %-12s %s" % (c["id"], c["type"], c["title"]))
    elif ok:
        print("Chưa thấy chat nào. Thêm bot vào nhóm nhận cảnh báo, gửi 1 tin vào nhóm, rồi chạy: notify find-chat")
    else:
        print("Chưa lấy được danh sách chat (%s). Kiểm tra Internet tới api.telegram.org." % err)
    chat = input("Nhập chat_id của nhóm nhận (nhóm thường là số âm): ").strip()
    label = input("Nhãn hiện đầu tin (vd: BV Phúc An; bỏ trống được): ").strip()
    cfg = _cfg(d)
    cfg.update({"chat_id": chat, "label": label, "enabled": False})
    try:
        C.write_config(d, cfg)
    except C.NotifyConfigError as e:
        print("Cấu hình không hợp lệ: %s" % e)
        return 2
    print("Xong. Thông báo vẫn TẮT. Thử: notify test  → rồi bật: notify enable")
    return 0


def cmd_status(d: str) -> int:
    n = K.NotifyController(d)
    s = n.status()
    print("Trạng thái: %s – %s" % (s["state"], s["message"]))
    if s.get("chat"):
        print("Nhóm nhận: %s | sự kiện: %s | token: %s" % (s["chat"], ",".join(s["events"]), "có" if s.get("has_token") else "chưa có"))
    return 0


def _set_enabled(d: str, on: bool) -> int:
    cfg = C.load_config(d)
    if cfg is None:
        print("Chưa cấu hình. Chạy: notify setup")
        return 2
    if on and not os.path.isfile(K.token_path(d)):
        print("Chưa có token. Chạy: notify setup")
        return 2
    cfg["enabled"] = on
    try:
        C.write_config(d, cfg)
    except C.NotifyConfigError as e:
        print("Không bật được: %s" % e)
        return 2
    print("Thông báo điện thoại: %s" % ("BẬT" if on else "TẮT"))
    return 0


def cmd_test(d: str, api_base=None) -> int:
    cfg = C.load_config(d)
    tok = K.load_token(d) if cfg else None
    if not cfg or not tok or not cfg["chat_id"]:
        print("Chưa đủ cấu hình (token + chat_id). Chạy: notify setup")
        return 2
    kw = {"api_base": api_base} if api_base else {}
    ok, st, err = T.send_message(tok, cfg["chat_id"], M.format_test(cfg["label"]), cfg["timeout_s"], **kw)
    print("Gửi tin thử: %s" % ("THÀNH CÔNG – kiểm tra điện thoại" if ok else "THẤT BẠI (%s)" % err))
    return 0 if ok else 1


def cmd_find(d: str, api_base=None) -> int:
    try:
        tok = K.load_token(d)
    except Exception as e:                                # noqa: BLE001
        print("Không đọc được token: %s" % type(e).__name__)
        return 2
    if not tok:
        print("Chưa có token. Chạy: notify setup")
        return 2
    kw = {"api_base": api_base} if api_base else {}
    ok, err, chats = T.find_chats(tok, **kw)
    if not ok:
        print("Thất bại (%s)" % err)
        return 1
    for c in chats:
        print("  %-16s %-12s %s" % (c["id"], c["type"], c["title"]))
    if not chats:
        print("Chưa thấy chat nào (gửi 1 tin vào nhóm có bot rồi chạy lại).")
    return 0


def cmd_check_logs(d: str) -> int:
    pat = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,60}|/bot\d+:")
    bad = []
    for r, _, fs in os.walk(d):
        for f in fs:
            if f.lower().endswith((".json", ".jsonl", ".log", ".txt", ".csv", ".md", ".html", ".tmp")):
                try:
                    if pat.search(open(os.path.join(r, f), "r", encoding="utf-8", errors="replace").read()):
                        bad.append(os.path.join(r, f))
                except OSError:
                    pass
    print("KHÔNG thấy token trong nhật ký/cấu hình/báo cáo." if not bad else "PHÁT HIỆN chuỗi giống token: %s" % bad)
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["setup", "find-chat", "status", "enable", "disable", "remove", "test", "check-logs"])
    ap.add_argument("--data-dir", default=default_data_dir())
    a = ap.parse_args(argv)
    d = os.path.abspath(a.data_dir)
    base = os.environ.get("LNM_NOTIFY_TEST_API_BASE") if os.environ.get("LNM_NOTIFY_TEST_MODE") == "1" else None   # chi cho kiem thu tu dong
    if base and not base.startswith("http://127.0.0.1:"):
        print("Tu choi: dia chi kiem thu chi duoc la http://127.0.0.1:<cong>.")
        return 2
    if a.command == "setup":
        return cmd_setup(d, base)
    if a.command == "status":
        return cmd_status(d)
    if a.command == "enable":
        return _set_enabled(d, True)
    if a.command == "disable":
        return _set_enabled(d, False)
    if a.command == "remove":
        print("Đã đổi tên tệp token thành .removed (hãy tự xóa nếu muốn)." if K.remove_token(d) else "Không có token.")
        return 0
    if a.command == "find-chat":
        return cmd_find(d, base)
    if a.command == "test":
        return cmd_test(d, base)
    return cmd_check_logs(d)


if __name__ == "__main__":
    sys.exit(main())
