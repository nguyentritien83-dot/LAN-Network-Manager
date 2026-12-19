"""NotifyController: nhan su kien tu Giam sat (khong chan vong ping), gui qua Telegram o luong rieng, ghi nhat ky khong bi mat."""
from __future__ import annotations

import json
import os
import queue
import threading
import time
from collections import deque
from typing import Any, Callable, Dict, Optional

from . import config as C
from . import dpapi
from . import message as M
from . import telegram as T

TOKEN_FILE = "telegram_token.dpapi"


def token_path(data_dir: str) -> str:
    return os.path.join(C.notify_dir(data_dir), TOKEN_FILE)


def store_token(data_dir: str, token: str) -> None:
    if not C.TOKEN_RE.match(token or ""):
        raise C.NotifyConfigError("Token khong dung dinh dang (dang 123456789:AA...).")
    blob = dpapi.protect(token.encode("ascii"))                 # phan giai luc goi (de test thay the duoc)
    dpapi.secure_write(token_path(data_dir), blob)


def load_token(data_dir: str) -> Optional[str]:
    p = token_path(data_dir)
    if not os.path.isfile(p):
        return None
    with open(p, "rb") as f:
        return dpapi.unprotect(f.read()).decode("ascii")


def remove_token(data_dir: str) -> bool:
    p = token_path(data_dir)
    if os.path.isfile(p):
        os.replace(p, p + ".removed")
        return True
    return False


class NotifyController:
    def __init__(self, data_dir: str, api_base: Optional[str] = None, logger: Any = None, clock: Callable[[], float] = time.time):
        self.data_dir = data_dir
        self._api = api_base or T.API_BASE
        self._log = logger
        self._clock = clock
        self._q: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue(maxsize=100)
        self._th: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._sent = deque()                    # thoi diem cac tin da gui (cua so 60 s)
        self._suppressed = 0
        self.last: Optional[Dict[str, Any]] = None
        self.counts = {"sent": 0, "failed": 0, "suppressed": 0}
        self._busy = threading.Event()

    def use_test_api_base(self, base: str) -> None:
        """CHI cho kiem thu: dia chi may chu gia, bat buoc loopback http://127.0.0.1:<cong>. Khong co duong cau hinh nao khac doi dia chi API."""
        if not str(base).startswith("http://127.0.0.1:"):
            raise ValueError("chi cho phep http://127.0.0.1:<cong>")
        self._api = base

    # -------------------------------------------------------------- trang thai
    def _cfg(self):
        try:
            return C.load_config(self.data_dir), None
        except Exception as e:                                  # noqa: BLE001
            return None, type(e).__name__

    def status(self) -> Dict[str, Any]:
        cfg, err = self._cfg()
        base = {"channel": "telegram", "installed": True, "counts": dict(self.counts), "last": self.last,
                "note": "Gửi cảnh báo ra điện thoại qua Telegram. Chỉ gửi tên thiết bị, IP nội bộ và giờ; không có dữ liệu bệnh nhân. Mặc định TẮT."}
        if err:
            return {**base, "state": "CONFIG_ERROR", "message": "Tệp cấu hình thông báo không hợp lệ (%s). Sửa hoặc chạy lại 'notify setup'." % err}
        if cfg is None:
            return {**base, "state": "NOT_CONFIGURED", "enabled": False, "message": "Chưa cấu hình. Chạy: LNM_B8.exe notify setup (nhập token tại máy)."}
        has_token = os.path.isfile(token_path(self.data_dir))
        base.update({"enabled": cfg["enabled"], "chat": C.mask_chat(cfg["chat_id"]), "events": cfg["events"], "label": cfg["label"], "has_token": has_token})
        if not cfg["enabled"]:
            return {**base, "state": "OFF", "message": "Đang TẮT (mặc định). Bật bằng: LNM_B8.exe notify enable"}
        if not has_token:
            return {**base, "state": "NO_TOKEN", "message": "Đã bật nhưng chưa có token. Chạy: LNM_B8.exe notify setup"}
        return {**base, "state": "READY", "message": "Sẵn sàng gửi: mất kết nối và có lại."}

    # -------------------------------------------------------------- nhat ky
    def _journal(self, rec: Dict[str, Any]) -> None:
        try:
            os.makedirs(C.notify_dir(self.data_dir), exist_ok=True)
            with open(os.path.join(C.notify_dir(self.data_dir), "notify_log.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass

    # -------------------------------------------------------------- gui
    def _send(self, cfg: Dict[str, Any], token: str, text: str) -> Dict[str, Any]:
        ok, st, err = T.send_message(token, cfg["chat_id"], text, cfg["timeout_s"], self._api)
        if not ok and err in ("TIMEOUT", "NETWORK", "HTTP_429", "HTTP_500", "HTTP_502", "HTTP_503"):
            time.sleep(min(5.0, 1.0 if self._api != T.API_BASE else 5.0))      # thu lai 1 lan
            ok, st, err = T.send_message(token, cfg["chat_id"], text, cfg["timeout_s"], self._api)
        return {"ok": ok, "http": st, "error": err or None}

    def _allow(self, cfg: Dict[str, Any]) -> bool:
        now = self._clock()
        while self._sent and now - self._sent[0] > 60:
            self._sent.popleft()
        return len(self._sent) < cfg["max_per_minute"]

    def _deliver(self, ev: Dict[str, Any]) -> None:
        cfg, err = self._cfg()
        key = M.event_key(ev)
        if err or not cfg or not cfg["enabled"] or key not in cfg["events"]:
            return
        try:
            token = load_token(self.data_dir)
        except Exception:                                       # noqa: BLE001
            token = None
        if not token:
            return
        rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": key, "incident": M.clean(ev.get("incident_id"), 20)}
        if not self._allow(cfg):
            self._suppressed += 1
            self.counts["suppressed"] += 1
            self._journal({**rec, "ok": False, "error": "SUPPRESSED_RATE_LIMIT"})
            return
        text = M.format_event(ev, cfg["label"], self._suppressed)
        r = self._send(cfg, token, text)
        self._sent.append(self._clock())
        if r["ok"]:
            self._suppressed = 0
            self.counts["sent"] += 1
        else:
            self.counts["failed"] += 1
        self.last = {"at": rec["t"], "event": key, **r}
        self._journal({**rec, **r})
        if not r["ok"] and self._log:
            self._log.error("Gui thong bao that bai: %s", r["error"])

    def _worker(self) -> None:
        while True:
            ev = self._q.get()
            if ev is None:
                return
            self._busy.set()
            try:
                self._deliver(ev)
            except Exception as e:                              # noqa: BLE001
                self.counts["failed"] += 1
                if self._log:
                    self._log.error("Loi thong bao: %s", type(e).__name__)
            finally:
                self._busy.clear()

    def on_event(self, ev: Dict[str, Any]) -> None:
        """Goi tu vong giam sat: KHONG chan, KHONG nem loi."""
        try:
            if M.event_key(ev) not in C.ALLOWED_EVENTS:
                return
            cfg, err = self._cfg()
            if err or not cfg or not cfg["enabled"]:
                return
            with self._lock:
                if self._th is None or not self._th.is_alive():
                    self._th = threading.Thread(target=self._worker, name="lnm-notify", daemon=True)
                    self._th.start()
            self._q.put_nowait(dict(ev))
        except Exception:                                       # noqa: BLE001
            pass

    def send_test(self) -> Dict[str, Any]:
        """Gui DUNG MOT tin thu (dong bo). Chi khi da bat + co token."""
        st = self.status()
        if st["state"] != "READY":
            return {"ok": False, "error": st["state"], "message": st["message"]}
        cfg, _ = self._cfg()
        r = self._send(cfg, load_token(self.data_dir), M.format_test(cfg["label"]))
        self.last = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": "TEST", **r}
        self._journal({"t": self.last["at"], "event": "TEST", **r})
        return {**r, "message": "Đã gửi tin thử." if r["ok"] else "Gửi thất bại (%s). Kiểm tra token, chat_id và đường ra Internet tới api.telegram.org." % r["error"]}

    def drain(self, timeout: float = 10.0) -> None:
        """Cho hang doi rong (dung cho kiem thu/tat ung dung)."""
        end = time.time() + timeout
        while time.time() < end and (not self._q.empty() or self._busy.is_set()):
            time.sleep(0.02)

    def close(self) -> None:
        self.drain(3.0)
        try:
            self._q.put_nowait(None)
        except queue.Full:
            pass
        if self._th is not None:
            self._th.join(1.0)
