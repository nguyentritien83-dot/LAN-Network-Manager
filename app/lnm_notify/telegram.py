"""Goi Telegram Bot API (HTTPS, xac thuc chung chi). Khong bao gio nem ngoai le ra ngoai, khong bao gio ghi URL/token vao thong bao loi."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

API_BASE = "https://api.telegram.org"           # HANG CO DINH: khong doc tu cau hinh (tranh doi huong token sang may chu khac)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):          # noqa: D401  khong theo chuyen huong
        return None


def _call(api_base: str, token: str, method: str, params: Dict[str, Any], timeout: float) -> Tuple[bool, Optional[int], str, Any]:
    """Tra (ok, http_status, ma_loi, json). ma_loi: '' | HTTP_<n> | TIMEOUT | NETWORK | BAD_RESPONSE | API_<error_code>."""
    url = "%s/bot%s/%s" % (api_base.rstrip("/"), token, method)
    req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as r:
            status, body = r.status, r.read(200000)
    except urllib.error.HTTPError as e:
        return False, e.code, "HTTP_%d" % e.code, None
    except (TimeoutError, urllib.error.URLError, OSError) as e:
        reason = getattr(e, "reason", e)
        return False, None, "TIMEOUT" if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower() else "NETWORK", None
    except Exception:                                # noqa: BLE001
        return False, None, "NETWORK", None
    try:
        j = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return False, status, "BAD_RESPONSE", None
    if not isinstance(j, dict) or j.get("ok") is not True:
        return False, status, "API_%s" % (j.get("error_code") if isinstance(j, dict) else "?"), None
    return True, status, "", j


def send_message(token: str, chat_id: str, text: str, timeout: float = 8, api_base: str = API_BASE) -> Tuple[bool, Optional[int], str]:
    ok, st, err, _ = _call(api_base, token, "sendMessage", {"chat_id": chat_id, "text": text[:1000], "disable_web_page_preview": "true"}, timeout)
    return ok, st, err


def find_chats(token: str, timeout: float = 10, api_base: str = API_BASE) -> Tuple[bool, str, List[Dict[str, str]]]:
    """Liet ke chat (id, loai, ten) tu getUpdates. KHONG tra noi dung tin nhan."""
    ok, st, err, j = _call(api_base, token, "getUpdates", {"limit": "100", "timeout": "0"}, timeout)
    if not ok:
        return False, err, []
    seen: Dict[str, Dict[str, str]] = {}
    for u in j.get("result", []):
        for k in ("message", "channel_post", "my_chat_member"):
            c = (u.get(k) or {}).get("chat")
            if isinstance(c, dict) and "id" in c:
                seen[str(c["id"])] = {"id": str(c["id"]), "type": str(c.get("type", "?"))[:20],
                                      "title": re.sub(r"[\x00-\x1f]", " ", str(c.get("title") or c.get("username") or c.get("first_name") or ""))[:40]}
    return True, "", list(seen.values())
