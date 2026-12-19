"""Cau hinh log cho LNM prototype (B1) - LOC bi mat truoc khi ghi.

Cach lam: moi dong log (ke ca traceback) di qua redact() o Formatter va Filter cua handler do setup_logging tao.
GIOI HAN (nen biet): loc theo mau chu, khong the bat moi bi mat dang van xuoi tu do
(vi du mat khau co dau cach, khong co tu khoa dung truoc). Quy tac van la: DUNG dua bi mat vao log ngay tu dau.
Prototype nay khong nhan Credential that.
"""
from __future__ import annotations

import logging
import os
import re
from logging.handlers import RotatingFileHandler
from typing import Any

REDACTED = "***"

_SENSITIVE_WORDS = (
    "password", "passwd", "pwd", "secret", "token", "community", "authkey", "auth_key",
    "privkey", "priv_key", "apikey", "api_key", "private_key", "credential", "passphrase",
    "authorization",
)


def is_sensitive_key(name: Any) -> bool:
    """Ten truong co kha nang chua bi mat (dung cho log, cau hinh va kho JSON)."""
    n = str(name).lower().replace("-", "_")
    if any(w in n for w in _SENSITIVE_WORDS):
        return True
    return n == "key" or n.endswith("_key") or n.startswith("key_")


_KEYWORDS = (r"(?:password|passwd|pwd|secret|token|community|auth[_-]?key|priv[_-]?key|api[_-]?key|"
             r"private[_-]?key|credential|passphrase|authorization|key)")
_KV = re.compile(
    r"""(?P<k>["']?[\w\-.]*""" + _KEYWORDS + r"""[\w\-.]*["']?\s*[:=]\s*)"""
    r"""(?P<v>"[^"]*"|'[^']*'|[^\s,;&}\])]+)""",
    re.IGNORECASE,
)
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]{6,}")
_URL_USERINFO = re.compile(r"(?i)(\b[a-z][a-z0-9+.\-]*://[^/\s:@]+:)[^@\s/]+@")
_CLI_FLAGS = re.compile(r"(?i)(\s-[AX]\s+)\S+")


def redact(text: str) -> str:
    """Thay gia tri bi mat trong chuoi bang ***."""
    if not text:
        return text
    text = _BEARER.sub(lambda m: m.group(1) + " " + REDACTED, text)
    text = _URL_USERINFO.sub(lambda m: m.group(1) + REDACTED + "@", text)
    text = _CLI_FLAGS.sub(lambda m: m.group(1) + REDACTED, text)
    text = _KV.sub(lambda m: m.group("k") + REDACTED, text)
    return text


def redact_mapping(obj: Any) -> Any:
    """Ban sao du lieu co cau truc (dict/list) voi gia tri cua truong nhay cam thay bang ***."""
    if isinstance(obj, dict):
        return {k: (REDACTED if is_sensitive_key(k) else redact_mapping(v)) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact_mapping(v) for v in obj]
    return obj


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


class RedactingFilter(logging.Filter):
    """Loc tang thong diep: ap dung ca khi handler khac gan them formatter rieng."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = redact(record.getMessage())
            record.args = None
        except Exception:
            record.msg = "(khong dinh dang duoc thong diep log)"
            record.args = None
        return True


class SafeStreamHandler(logging.StreamHandler):
    """Console: ky tu ngoai bang ma cua console (vd cp1252 tren Windows) bi thay bang '?', khong lam sap chuong trinh (B5)."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record) + self.terminator
            enc = getattr(self.stream, "encoding", None) or "utf-8"
            self.stream.write(msg.encode(enc, "replace").decode(enc, "replace") if isinstance(msg, str) else msg)
            self.flush()
        except Exception:
            self.handleError(record)


_MARK = "_lnm_handler"
_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def setup_logging(log_dir: str, level: str = "INFO", name: str = "lnm", console: bool = False,
                  max_bytes: int = 1_000_000, backups: int = 3) -> logging.Logger:
    """Tao logger ghi vao <log_dir>/lnm.log (xoay vong), co loc bi mat. Goi lai nhieu lan khong nhan doi dong log."""
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger(name)
    shutdown_logging(logger)
    logger.setLevel(getattr(logging, str(level).upper(), logging.INFO))
    logger.propagate = False  # tranh log di tiep len root handler khong co bo loc

    handlers = [RotatingFileHandler(os.path.join(log_dir, "lnm.log"), maxBytes=max_bytes,
                                    backupCount=backups, encoding="utf-8")]
    if console:
        handlers.append(SafeStreamHandler())
    for h in handlers:
        h.setFormatter(RedactingFormatter(_FORMAT))
        h.addFilter(RedactingFilter())
        setattr(h, _MARK, True)
        logger.addHandler(h)
    return logger


def shutdown_logging(logger: logging.Logger) -> None:
    """Go va dong cac handler do setup_logging tao (can thiet tren Windows de nha khoa tep)."""
    for h in list(logger.handlers):
        if getattr(h, _MARK, False):
            logger.removeHandler(h)
            try:
                h.close()
            except Exception:
                pass
